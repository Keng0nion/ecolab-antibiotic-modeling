import csv
from pathlib import Path
import numpy as np
import pytest
from validation.models.two_stage_regoes import predict,stage_one,weights,analyze,METHODS,SIGN

@pytest.fixture
def rows():
    with (Path(__file__).parents[1]/'datasets/r02_synthetic.csv').open() as f: return list(csv.DictReader(f))

def test_model():
    z=np.log([.4,1.2,1.4,1.]); assert predict(np.array([0.,1.]),z)==pytest.approx([.4,0])

def test_stage_one(rows):
    g=stage_one(rows); assert len(g)==21; assert all(x['df']==3 and x['variance']>0 for x in g)

@pytest.mark.parametrize('method',METHODS)
def test_fit(rows,method):
    r=analyze(rows,method); assert r['status']=='GRID_CONSISTENT'; assert r['residual_df']==17; assert len(r['profiles'])==4; assert 0<=r['shrinkage']<=1
    assert r['parameters']['psiMax']==pytest.approx(.4,abs=.1)
    assert all(p['delta_nll']>=0 for ps in r['profiles'].values() for p in ps)

def test_censor_rejected(rows):
    rows[0]['censoring']='left'
    with pytest.raises(ValueError,match='uncensored'): stage_one(rows)

def test_duplicate_rejected(rows):
    with pytest.raises(ValueError,match='trajectory'): stage_one(rows+[rows[0]])

def test_zero_variance():
    with pytest.raises(ValueError,match='Positive'): weights([{'variance':0,'df':3}]*5,'WLS')
