import pytest
from nlp.evaluator import compute_metrics,calibration,_map_stars_to_label,validate_splits,paired_bootstrap


def test_metrics():
    rows=[{'id':str(i),'cluster_id':str(i),'true_label':t,'predicted_label':p} for i,(t,p) in enumerate([('POSITIVE','POSITIVE'),('NEGATIVE','POSITIVE'),('NEUTRAL','ABSTAIN'),('NEGATIVE',None)])]
    m=compute_metrics(rows)
    assert m['accuracy']==.25 and m['coverage']==.5 and m['accepted_accuracy']==.5
    assert m['per_class']['NEGATIVE']['recall']==0
    assert m['confusion_matrix'][0][-1]==1
    assert compute_metrics([])['accuracy'] is None
    assert compute_metrics([rows[0]])['per_class']['NEUTRAL']['f1'] is None
    assert paired_bootstrap(rows,rows)['accuracy_delta_ci95']==[0,0]


def test_stars_and_calibration():
    assert _map_stars_to_label(99) is None
    assert _map_stars_to_label(5,'reddit') is None
    assert _map_stars_to_label(3)=='NEUTRAL'
    r={'true_label':'POSITIVE','probabilities':{'POSITIVE':.8,'NEGATIVE':.1,'NEUTRAL':.1}}
    c=calibration([r]);assert c['ece']==pytest.approx(.2) and c['brier']==pytest.approx(.06)
    assert calibration([])['brier'] is None
    with pytest.raises(ValueError):calibration([r|{'probabilities':{'POSITIVE':2}}])


def test_leakage():
    rows=[dict(split=s,cluster_id=str(i),native_id=str(i),true_label='POSITIVE',text=f'text{i}') for i,s in enumerate(['train','dev','test'])]
    validate_splits(rows)
    rows[2]['cluster_id']='0'
    with pytest.raises(ValueError):validate_splits(rows)
