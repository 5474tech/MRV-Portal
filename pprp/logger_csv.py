import csv
import io
import math
import re
from datetime import datetime

LOGGERS = {'Simpai_2': 0, 'Bakong_1': 1, 'Tg. Medang_1': 1, 'Bkt. Bangkong': 1}


def normalized(text):
    return re.sub('[^a-z0-9]', '', text.lower())


def headers(stream):
    title = ''
    for line_no, line in enumerate(stream, 1):
        if line_no > 30:
            break
        if 'plot title' in line.lower() and 'date' not in line.lower():
            title = re.split('plot title', line, flags=re.I)[-1].strip(' :,;"\t\r\n')
        if 'date' not in line.lower() and 'timestamp' not in line.lower():
            continue
        for sep in (',', ';', '\t'):
            fields = next(csv.reader([line], delimiter=sep))
            columns = {}
            for i, field in enumerate(fields):
                key = normalized(field.split('(')[0])
                for name, aliases in {
                    'dt': ('datetime', 'timestamp', 'datetimegmt0800'),
                    'rain': ('rain', 'rainmm', 'rainfall', 'rainfallmm'),
                    'temp': ('temp', 'tempc', 'temperature', 'temperaturec'),
                    'rh': ('rh', 'relativehumidity'),
                    'logger': ('logger', 'loggerplottitle', 'plottitle')
                }.items():
                    if key in aliases:
                        if name in columns:
                            raise ValueError('Multiple columns for ' + name)
                        columns[name] = i
            if {'dt','rain','temp','rh'} <= columns.keys():
                date = fields[columns['dt']].upper()
                if ('GMT' in date or 'UTC' in date) and not re.search(r'(GMT|UTC)\s*\+0?8:?00', date):
                    raise ValueError('Use GMT+08:00 timestamps.')
                temp, rain = (fields[columns[k]].lower() for k in ('temp','rain'))
                if re.search(r'Ã‚Â°\s*f|fahrenheit|\bf\b',temp) or re.search(r'\bin\b|inch|tips|counts',rain):
                    raise ValueError('Use Celsius and rainfall in mm.')
                return columns, title, csv.reader(stream, delimiter=sep, strict=True), line_no
    raise ValueError('Expected Date Time, Rain (mm), Temp (C) and RH (%) headers.')


def timestamp(value, order):
    if re.match(r'^\d{4}-', value):
        dt = datetime.fromisoformat(value)
        if dt.tzinfo or len(value) < 16:
            raise ValueError('Expected local date and time.')
        return dt
    date, clock = value.split(None, 1)
    x, y, year = date.split('/')
    if not order:
        if int(x)>12:
            order='dmy'
        elif int(y)>12:
            order='mdy'
        else:
            raise ValueError('Choose DD/MM or MM/DD for ambiguous dates.')
    fmt = '%d/%m/' if order=='dmy' else '%m/%d/'
    fmt += '%y ' if len(year)==2 else '%Y '
    ampm = clock.upper().endswith(('AM','PM'))
    fmt += '%I:%M' if ampm else '%H:%M'
    if clock.count(':')==2:
        fmt += ':%S'
    return datetime.strptime(value, fmt + (' %p' if ampm else ''))


def number(value):
    if value.lower() in ('','na','n/a','null','missing','--'):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Invalid number')
    return None if result == -888.88 else result


def excel_stream(source, stream):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    from zipfile import BadZipFile
    from xml.etree.ElementTree import ParseError
    from contextlib import closing

    try:
        with closing(load_workbook(source, read_only=True, data_only=True)) as book:
            if len(book.worksheets) != 1:
                raise ValueError('Use a single HOBOware worksheet per upload.')
            writer = csv.writer(stream)
            for row in book.worksheets[0].values:
                writer.writerow(row)
    except (BadZipFile, InvalidFileException, KeyError, ParseError, OSError, IndexError) as exc:
        raise ValueError('Cannot read this Excel workbook.') from exc
    stream.seek(0)


def import_logger(c, file, stations, selected, order, actor):
    from tempfile import SpooledTemporaryFile

    if not file or not file.filename.lower().endswith(('.csv', '.xlsx')):
        raise ValueError('Select a CSV or XLSX file.')
    if file.filename.lower().endswith('.xlsx'):
        with SpooledTemporaryFile(max_size=4194304, mode='w+', encoding='utf-8', newline='') as stream:
            excel_stream(file.stream, stream)
            return import_rows(c, stream, file.filename, stations, selected, order, actor)
    encoding = 'utf-8-sig'
    try:
        file.stream.read(8192).decode(encoding)
    except UnicodeDecodeError:
        encoding = 'cp1252'
    file.stream.seek(0)
    stream = io.TextIOWrapper(file.stream, encoding=encoding, newline='')
    return import_rows(c, stream, file.filename, stations, selected, order, actor)


def import_rows(c, stream, filename, stations, selected, order, actor):
    if selected and selected not in LOGGERS or order not in ('','dmy','mdy'):
        raise ValueError('Invalid logger or date format.')
    cols, title, rows, offset = headers(stream)
    if not order:
        # Infer a single date order from the first unambiguous date in the file.
        for row in rows:
            if len(row) > cols['dt']:
                match = re.match(r'\s*(\d{1,2})/(\d{1,2})/', row[cols['dt']])
                if match and max(map(int, match.groups())) > 12:
                    order = 'dmy' if int(match[1]) > 12 else 'mdy'
                    break
        stream.seek(0)
        cols, title, rows, offset = headers(stream)
    c.execute('create temp table incoming(station,dt,rain,temp,rh,logger)')
    total = 0
    invalid_temp = 0
    station = None
    for row in rows:
        if not any(v.strip() for v in row):
            continue
        try:
            def cell(key):
                return row[cols[key]].strip()
            label = (cell('logger') if 'logger' in cols else '') or title
            detected = next((k for k in LOGGERS if normalized(k)==normalized(label)), None)
            if detected and selected and selected != detected:
                raise ValueError('Selected logger differs from file.')
            logger = detected or selected
            if not logger:
                raise ValueError('Select the logger for this file.')
            if station and station != stations[LOGGERS[logger]]:
                raise ValueError('Upload one station at a time.')
            station = stations[LOGGERS[logger]]
            raw = cell('dt')
            dt = timestamp(raw, order)
            rain,temp,rh = (number(cell(k)) for k in ('rain','temp','rh'))
            # The historical Simpai workbook excludes extreme sensor errors.
            if temp is not None and abs(temp) > 100:
                temp = None
                invalid_temp += 1
            if (rain is not None and rain<0) or (rh is not None and not 0<=rh<=100):
                raise ValueError('Invalid rain or RH.')
            c.execute('insert into incoming values(?,?,?,?,?,?)',(station,str(dt),rain,temp,rh,logger))
            total += 1
        except (IndexError, ValueError) as exc:
            raise ValueError(f'Row {offset+rows.line_num}: {exc}') from exc
    if not total:
        raise ValueError('No readings found.')
    # Snapshot overlaps before insertion so repeated times in a new logger file survive.
    source = filename.replace(chr(92),'/').split('/')[-1]
    c.commit()
    c.execute('begin immediate')
    c.execute("""create temp table fresh as select * from incoming i where not exists
        (select 1 from readings r where r.station=i.station and r.dt in
        (i.dt, case when substr(i.dt,17)=':00' then substr(i.dt,1,16) end))""")
    added = c.execute("""insert into readings(station,dt,rain,temp,rh,logger,source)
        select station,dt,rain,temp,rh,logger,? from fresh""",(source,)).rowcount
    message = f'{station} Ã¢â‚¬Â¢ {added:,} added, {total-added:,} skipped (existing timestamps).'
    if invalid_temp:
        message += f' File contains {invalid_temp} temperatures outside ?100 ?C, treated as missing.'
    c.execute('insert into audit(actor,action) values(?,?)',(actor,f'Upload {source}: {message}'))
    return message
