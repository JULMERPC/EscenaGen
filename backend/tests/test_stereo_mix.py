import subprocess

import numpy as np
import pytest
import soundfile as sf

from backend.models.timeline import Timeline
from backend.services import timeline_service as service
from backend.tests.test_timeline import timeline_project


def test_stereo_channels_remain_distinct_and_mono_stays_centered(timeline_project,tmp_path):
    _,project,source=timeline_project
    rate=48000;t=np.arange(rate)/rate
    stereo=np.column_stack([.12*np.sin(2*np.pi*440*t),.08*np.sin(2*np.pi*880*t)])
    music=tmp_path/'stereo.wav';sf.write(music,stereo,rate,subtype='FLOAT')
    asset=service.register_asset(project,music,'Stereo','audio')
    voice=tmp_path/'mono.wav';sf.write(voice,np.ones(rate)*.03,rate,subtype='FLOAT')
    mono=service.register_asset(project,voice,'Mono','audio')
    doc=Timeline.model_validate({'clips':[{'id':'cut','asset_id':source['id'],'start':0,'end':1}],
      'music':{'asset_id':asset['id'],'volume':1.5,'fade_out':0},
      'narration':{'asset_id':mono['id'],'volume':1,'fade_out':0}})
    output=tmp_path/'mix.wav';service._mix_audio(project,doc,output,1)
    data,sr=sf.read(output,always_2d=True)
    assert sr==rate and data.shape==(rate,2)
    assert np.sqrt(np.mean((data[:,0]-data[:,1])**2))>.1
    assert data[:,0].mean()==pytest.approx(.03,abs=.001)
    assert data[:,1].mean()==pytest.approx(.03,abs=.001)
    assert np.sqrt(np.mean((data[:,0]-.03)**2))==pytest.approx(.12*1.5/np.sqrt(2),abs=.002)
