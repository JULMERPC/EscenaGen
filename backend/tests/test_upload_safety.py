from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import subprocess

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.main import app
from backend.api.routes.media import _store_upload


def test_simultaneous_homonymous_uploads_never_overwrite(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'data_dir',str(tmp_path))
    contents=[f'clip-{i}'.encode() for i in range(12)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        paths=list(pool.map(lambda data:_store_upload('test',UploadFile(filename='trailer.mp4',file=BytesIO(data))),contents))
    assert len(set(paths))==12
    assert [p.read_bytes() for p in paths]==contents
    assert all(p.parent==tmp_path/'projects/test/media' for p in paths)


def test_invalid_upload_is_removed_but_local_source_is_preserved(tmp_path):
    with TestClient(app) as client:
        project=client.post('/api/projects',json={'name':'Uploads','work_title':'Uploads'}).json()['id']
        folder=settings.path('projects',project,'media')
        before=set(folder.iterdir())
        result=client.post(f'/api/projects/{project}/media',files={'file':('trailer.mp4',b'invalid','video/mp4')})
        assert result.status_code==422
        assert set(folder.iterdir())==before
        source=tmp_path/'original.mp4';source.write_bytes(b'preserve original')
        assert client.post(f'/api/projects/{project}/media',data={'path':str(source)}).status_code==422
        assert source.read_bytes()==b'preserve original'


def test_failed_upload_does_not_leave_partial_file(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'data_dir',str(tmp_path))
    class BrokenUpload:
        filename='trailer.mp4'
        class Reader:
            def read(self,*args):raise OSError('interrupted')
        file=Reader()
    with pytest.raises(OSError):_store_upload('test',BrokenUpload())
    assert list((tmp_path/'projects/test/media').iterdir())==[]


def test_valid_homonymous_imports_keep_display_names_and_original_bytes(tmp_path):
    source=tmp_path/'source.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=blue:s=64x64:d=0.2','-c:v','libx264',str(source)],check=True)
    original=source.read_bytes()
    with TestClient(app) as client:
        project=client.post('/api/projects',json={'name':'Repeated names','work_title':'Imports'}).json()['id']
        contents=[original+b'\0'*i for i in range(3)]
        rows=[]
        for data in contents:
            result=client.post(f'/api/projects/{project}/media',files={'file':('trailer.mp4',data,'video/mp4')})
            assert result.status_code==201,result.text
            rows.append(result.json())
        assert {r['filename'] for r in rows}=={'trailer.mp4'}
        assert len({r['path'] for r in rows})==3
        assert [Path(r['path']).read_bytes() for r in rows]==contents
        assert source.read_bytes()==original
