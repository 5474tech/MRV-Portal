"""Build station locations from the JPS Public InfoBanjir map feed."""
import json
import math
from pathlib import Path
import sys
from urllib.request import urlopen
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent
URL = 'https://publicinfobanjir.water.gov.my/wp-content/themes/enlighten/data/latestreadingstrendabc.json'
LIMIT = 15000
project = Transformer.from_crs(4326, 32648, always_xy=True).transform


def rings(geometry):
    polygons = geometry['coordinates']
    if geometry['type'] == 'Polygon':
        polygons = [polygons]
    return [[[project(*point) for point in ring] for ring in polygon] for polygon in polygons]


def distance(x, y, polygons):
    # Even-odd crossings account for interior holes. Use segment distances in UTM 48N.
    best = math.inf
    for polygon in polygons:
        inside = False
        for ring in polygon:
            for (a,b),(c,d) in zip(ring,ring[1:]):
                dx,dy = c-a,d-b
                if (b>y)!=(d>y) and x<a+(y-b)*dx/dy:
                    inside = not inside
                t = max(0,min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy or 1)))
                best = min(best,math.hypot(x-a-t*dx,y-b-t*dy))
        if inside:
            return 0
    return best


def build(records):
    area=json.loads((ROOT/'project.json').read_text(encoding='utf8'))['area']
    polygons=[poly for f in area['features'] for poly in rings(f['geometry'])]
    stations=[]
    for r in records:
        types=sorted(set(r['i'].split(',')) & {'WL','RF'})
        if not types:
            continue
        try:
            lon,lat=float(r['d']),float(r['c'])
        except (TypeError,ValueError):
            continue
        if not (102.9<lon<103.65 and 2.7<lat<3.8):
            continue
        meters=distance(*project(lon,lat),polygons)
        if meters>LIMIT:
            continue
        details={'JPS ID':r['a'],'District':r['e'],'Basin':r['h'],
                 'Location':'Inside project area' if not meters else f'{meters/1000:.2f} km outside',
                 'Measurements':' + '.join('Rainfall' if k=='RF' else 'Water level' for k in types)}
        stations.append(dict(type='Feature',geometry=dict(type='Point',coordinates=[lon,lat]),
                             properties=dict(title=r['b'],details=details,types=types)))
    if not all(any(k in f['properties']['types'] for f in stations) for k in ['RF','WL']):
        raise ValueError('Incomplete JPS response')
    return dict(type='FeatureCollection',source=URL,features=stations)


if __name__=='__main__':
    if len(sys.argv)>1:
        raw=Path(sys.argv[1]).read_bytes()
    else:
        with urlopen(URL,timeout=25) as response:
            raw=response.read()
    data=build(json.loads(raw))
    (ROOT/'jps.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
    for f in data['features']:
        p=f['properties']
        print(p['title'],p['types'],p['details']['Location'])
