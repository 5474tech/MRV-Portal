"""Rebuild the private GeoJSON bundle from the supplied project shapefiles."""
from pathlib import Path
import sys,json
import shapefile
from pyproj import CRS,Transformer

SOURCES={
    'zone':('PPRP_Projectzone_Communities','Project Zone Communities','village', ['village','Area (ha)','LANDUSE','FOREST RES']),
    'comp':('compartment_seppsf','Forest compartments','LHUTAN_V_3',['LHUTAN_V_2','LHUTAN_V_4','Shape_Area']),
    'area':('PPRP_Project_Area_Audit','Project Area · Audit','FOR_DIST',['STATE','FOR_DIST','FOR_TYPE']),
    'pz':('Piezometer_2025 MR2','Piezometers · MR2','New PZ ID',['Old Piezom','Forest Res','Sector','Strata','Remarks']),
    'block':('Canal Block_20251210','Canal blocks','New ID',['Sector','Area/Dome','When const','Current Co','Category','Organisati','Year Const']),
    'weather':('Enggang weather station','Enggang stations','name',['ele','time']),
    'met':('Weather Station location','MET Malaysia','Name',[])
}
def convert(root):
    sources={p.stem:p for p in root.rglob('*.shp')}
    bundle={}
    for key,(name,label,field,attrs) in SOURCES.items():
        p=sources[name]
        crs=CRS.from_wkt(p.with_suffix('.prj').read_text())
        transform=Transformer.from_crs(crs,4326,always_xy=True,allow_ballpark=False)
        def project(coords):
            if isinstance(coords[0],(int,float)):
                x,y=transform.transform(*coords[:2],errcheck=True)
                if not (102<x<104 and 2<y<4):
                    raise ValueError((p,x,y))
                return [round(x,7),round(y,7)]
            return [project(c) for c in coords]
        features=[]
        with shapefile.Reader(str(p),encodingErrors='replace') as reader:
            for i,s in enumerate(reader.iterShapeRecords(),1):
                record=s.record.as_dict()
                geom=s.shape.__geo_interface__
                geom['coordinates']=project(geom['coordinates'])
                vals={k:record[k] for k in attrs if record[k] not in ('',None)}
                if key=='comp':
                    vals={'Forest':record['LHUTAN_V_2'],'Compartment':record['LHUTAN_V_4'],'Area (ha)':round(record['Shape_Area']/10000,2)}
                title=str(record[field] or f'{label} {i}').strip()
                if key=='area': title=label
                features.append(dict(type='Feature',geometry=geom,properties=dict(title=title,details=vals)))
        print(key,len(features),crs.to_epsg(),features[0]['properties'],flush=True)
        bundle[key]=dict(type='FeatureCollection',label=label,features=features)
    return bundle

if __name__=='__main__':
    data=convert(Path(sys.argv[1]))
    Path(__file__).with_name('project.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
