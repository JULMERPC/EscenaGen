"""Add CUDA 13 from the same official portable Ollama release, preserving CPU files."""
import hashlib
import json
import shutil
import struct
import zlib
from pathlib import Path
from prepare_ollama import ROOT, CACHE, DEST, SIZE, URL, VERSION, download

CHUNK=16*1024*1024

def entries(data):
    p=data.find(b'PK\x01\x02');result=[]
    while p>=0 and data[p:p+4]==b'PK\x01\x02':
        v=struct.unpack_from('<4s6H3I5H2I',data,p);n,x,c=v[10:13]
        name=data[p+46:p+46+n].decode('utf-8')
        if name.startswith('lib/ollama/cuda_v13/') and not name.endswith('/'):
            result.append(dict(name=name,method=v[4],crc=v[7],packed=v[8],size=v[9],offset=v[-1]))
        p+=46+n+x+c
    if not any(r['name'].endswith('/ggml-cuda.dll') for r in result):raise ValueError('No hay bibliotecas CUDA 13 en el indice oficial.')
    return result

def main():
    tail=CACHE/'ollama-tail.bin';download(tail,SIZE-131072,SIZE-1)
    rows=entries(tail.read_bytes());start=min(r['offset'] for r in rows)
    end=max(r['offset']+30+len(r['name'].encode())+r['packed'] for r in rows)-1
    folder=CACHE/'ollama-cuda13';folder.mkdir(exist_ok=True)
    total=end-start+1
    archive=folder/'cuda13.zip.part'
    if not archive.exists() or archive.stat().st_size!=total:
        for index,offset in enumerate(range(start,end+1,CHUNK)):
            finish=min(end,offset+CHUNK-1)
            download(folder/f'{index:03}.part',offset,finish)
            print(f'Descarga CUDA: {100*(finish-start+1)/total:.1f}%',flush=True)
        with archive.open('wb') as dest:
            for index,_ in enumerate(range(start,end+1,CHUNK)):
                with (folder/f'{index:03}.part').open('rb') as source:shutil.copyfileobj(source,dest)
    stage=folder/'verificado';stage.mkdir(exist_ok=True)
    hashes={}
    with archive.open('rb') as source:
        for row in rows:
            source.seek(row['offset']-start)
            local=struct.unpack('<4s5H3I2H',source.read(30))
            if local[0]!=b'PK\x03\x04':raise ValueError('Cabecera ZIP no valida.')
            source.seek(local[-2]+local[-1],1)
            target=stage/Path(row['name']).name
            decoder=zlib.decompressobj(-15) if row['method']==8 else None
            if row['method'] not in (0,8):raise ValueError('Compresion no compatible.')
            remaining=row['packed'];crc=0;length=0;sha=hashlib.sha256()
            with target.open('wb') as dest:
                while remaining:
                    part=source.read(min(1024*1024,remaining))
                    if not part:raise ValueError('Descarga incompleta.')
                    remaining-=len(part);data=decoder.decompress(part) if decoder else part
                    dest.write(data);crc=zlib.crc32(data,crc);length+=len(data);sha.update(data)
                if decoder:
                    data=decoder.flush();dest.write(data);crc=zlib.crc32(data,crc);length+=len(data);sha.update(data)
            if crc&0xffffffff!=row['crc'] or length!=row['size']:raise ValueError('No coincide CRC/tamano: '+row['name'])
            hashes[target.name]=sha.hexdigest()
            print('Verificado: '+target.name,flush=True)
    target=DEST/'lib/ollama/cuda_v13'
    target.mkdir(parents=True,exist_ok=True)
    for source in stage.iterdir():shutil.copy2(source,target/source.name)
    metadata=dict(version=VERSION,source=URL,backend='CPU + NVIDIA CUDA 13',
                  verification='Official HTTPS ZIP entries verified by CRC32 and size; extracted file SHA256 recorded',cuda13_sha256=hashes)
    (DEST/'source.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print('CUDA 13 preparado. Los modelos y las bibliotecas CPU se conservaron.',flush=True)

if __name__=='__main__':main()
