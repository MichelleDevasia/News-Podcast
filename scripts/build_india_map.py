"""Build a small SVG geometry module from the attributed India Map Hub GeoJSON.

Download https://indiamaphub.pages.dev/data/india-states.geojson locally first.
Names/codes are resolved against the existing backend registry, never a second list.
"""
import argparse
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.app.core.india import resolve_state, INDIA_STATES_AND_UTS


def simplify(points,tolerance=.018):
    if len(points)<5:return points
    keep={0,len(points)-1};stack=[(0,len(points)-1)]
    while stack:
        first,last=stack.pop();a,b=points[first],points[last];dx,dy=b[0]-a[0],b[1]-a[1]
        norm=dx*dx+dy*dy;best=-1;chosen=first
        for i in range(first+1,last):
            p=points[i];t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/norm)) if norm else 0
            distance=(p[0]-a[0]-t*dx)**2+(p[1]-a[1]-t*dy)**2
            if distance>best:best=distance;chosen=i
        if best>tolerance*tolerance:
            keep.add(chosen);stack.extend([(first,chosen),(chosen,last)])
    result=[points[i] for i in sorted(keep)]
    return result if len(result)>=4 else points


def project(point):
    return [round(103+(point[0]-68)*13.0,2),round(22+(37.5-point[1])*15.0,2)]


def area(ring):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:])))/2


def center(ring):
    signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
    if abs(signed)<1e-10:return ring[0]
    x=sum((a[0]+b[0])*(a[0]*b[1]-b[0]*a[1]) for a,b in zip(ring,ring[1:]))/(3*signed)
    y=sum((a[1]+b[1])*(a[0]*b[1]-b[0]*a[1]) for a,b in zip(ring,ring[1:]))/(3*signed)
    # Use an interior scanline midpoint if a concave polygon's centroid lies outside.
    crossings=[]
    for a,b in zip(ring,ring[1:]):
        if (a[1]>y)!=(b[1]>y):crossings.append(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]))
    crossings.sort()
    intervals=list(zip(crossings[::2],crossings[1::2]))
    if intervals and not any(left<=x<=right for left,right in intervals):
        left,right=max(intervals,key=lambda pair:pair[1]-pair[0]);x=(left+right)/2
    return [x,y]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'frontend/src/data/indiaRegions.ts')
    args=parser.parse_args();data=json.loads(args.input.read_text(encoding='utf-8'));regions=[]
    for feature in data['features']:
        entry=resolve_state(feature['properties']['name']);geometry=feature['geometry']
        polygons=[geometry['coordinates']] if geometry['type']=='Polygon' else geometry['coordinates']
        largest=max((poly[0] for poly in polygons),key=area)
        paths=[]
        for polygon in polygons:
            for ring in polygon:
                points=[project(p) for p in simplify(ring)]
                paths.append('M'+'L'.join(str(x)+','+str(y) for x,y in points)+'Z')
        regions.append(dict(code=entry['code'],path=''.join(paths),point=project(center(largest)),small=area(largest)<.14))
    expected={entry['code'] for entry in INDIA_STATES_AND_UTS if entry['code']}
    if {row['code'] for row in regions}!=expected or len(regions)!=36:raise ValueError('Map does not match all 36 registry regions')
    regions.sort(key=lambda r:r['code'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    text='// Derived from India Map Hub / DataMeet / Natural Earth. CC BY 4.0.\n// Simplified and projected for this interface; see INDIA_MAP_LICENSE.md.\n'
    text+='export interface IndiaRegionGeometry {code:string;path:string;point:readonly [number,number];small:boolean}\n'
    text+='export const INDIA_REGIONS:readonly IndiaRegionGeometry[] = '+json.dumps(regions,separators=(',',':'))+';\n'
    args.output.write_text(text,encoding='utf-8');print(json.dumps({'regions':len(regions),'generated_bytes':len(text.encode())}))


if __name__=='__main__':main()
