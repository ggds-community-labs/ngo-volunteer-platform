import os,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
os.environ['APP_DB']=str(Path(tempfile.mkdtemp())/'test.db')
from app import app
from core import db

def test_volunteer():
 c=TestClient(app)
 with db() as x:x.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',('Community group','Clean-up','Accra','Community clean-up drive'))
 assert 'Clean-up' in c.get('/').text
 r=c.post('/join/1',data={'alias':'Test volunteer','motivation':'I can help with community organising.'},follow_redirects=False)
 assert r.status_code==303
 assert c.get(r.headers['location']).status_code==200
 assert c.get('/track/wrong').status_code==404

def test_search_and_paginate_volunteer_opportunities():
 c=TestClient(app)
 with db() as x:
  x.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',('Green 50%','Repair trees','Kumasi','Day volunteering'))
  x.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',('Green 5000','Repair roads','Kumasi','Other work'))
  for idx in range(25):x.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',(f'Group {idx}',f'Volunteer role {idx}','Accra','Local opportunity'))
 assert 'Repair trees' in c.get('/?q=50%25').text
 assert 'Repair roads' not in c.get('/?q=50%25').text
 assert 'Next page' in c.get('/').text
 assert 'Previous page' in c.get('/?page_num=2').text
 assert c.get('/?page_num=-1').status_code==422
 assert c.get('/?q='+('a'*101)).status_code==422
 assert '<script>' not in c.get('/?q=%3Cscript%3E').text


def test_large_streamed_body_rejected_and_wrong_media_type():
    from urllib.parse import urlencode
    c=TestClient(app)
    payload=urlencode({'alias':'Test volunteer','motivation':'I can help organise local community programmes.'}).encode('utf-8')
    def chunks():
        yield payload
        yield b'&filler=' + b'x' * 21000
    resp=c.post('/join/1', content=chunks(), headers={'Content-Type':'application/x-www-form-urlencoded'}, follow_redirects=False)
    assert resp.status_code == 413, resp.text
    resp=c.post('/join/1', content=b'{"hello": "world"}', headers={'Content-Type':'application/json'})
    assert resp.status_code == 415
    invalid=c.post('/join/1',content=b'%FF=invalid',headers={'Content-Type':'application/x-www-form-urlencoded'})
    assert invalid.status_code == 422


def test_submission_rate_limit_without_client_ip_storage():
    c=TestClient(app)
    from core import db
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS submission_limits(client_key TEXT NOT NULL,created_at INTEGER NOT NULL)')
        conn.execute('DELETE FROM submission_limits')
        conn.execute("INSERT OR REPLACE INTO opportunities(id,organisation,title,location,description,active) VALUES(1,'Test NGO','Test opportunity','Accra','Test programme',1)")
    for _ in range(10):
        resp=c.post('/join/1',data={'alias':'Test volunteer','motivation':'I can help organise local community programmes.'},follow_redirects=False)
        assert resp.status_code == 303, resp.text
    blocked=c.post('/join/1',data={'alias':'Test volunteer','motivation':'I can help organise local community programmes.'},follow_redirects=False)
    assert blocked.status_code == 429
    assert blocked.headers.get('retry-after') == '3600'
    with db() as conn:
        keys=conn.execute('SELECT DISTINCT client_key FROM submission_limits').fetchall()
        assert len(keys)==1 and len(keys[0][0])==64
        assert 'testclient' not in keys[0][0]


def test_preview_fixtures_facets_detail_and_validation():
    from app import seed_preview
    seed_preview()
    seed_preview()
    c = TestClient(app)
    catalog = c.get('/?cause=Education&commitment=Weekly')
    assert catalog.status_code == 200
    assert '1 matching opportunities' in catalog.text
    assert 'Practice Reading Club' in catalog.text
    assert 'Shoreline Steward Day' not in catalog.text
    assert c.get('/?cause=not-valid').status_code == 422
    with db() as conn:
        item = conn.execute("SELECT id FROM opportunities WHERE title='Practice Reading Club'").fetchone()[0]
    summary = c.get(f'/opportunities/{item}')
    assert '2 hours per week' in summary.text
    assert 'Verification not confirmed' in summary.text
    profile = c.get('/organisations/', params={'name':'Fictional Civic Circle'})
    assert 'Stories and Supplies Desk' in profile.text
    assert 'Shoreline Steward Day' not in profile.text
    assert c.get('/opportunities/99999').status_code == 404
    form = c.post(f'/join/{item}', data={'alias':'<x>','motivation':'no'})
    assert form.status_code == 422
    assert 'Check your registration' in form.text
    assert 'aria-describedby="motivation-error"' in form.text
    assert 'value="&lt;x&gt;"' in form.text
