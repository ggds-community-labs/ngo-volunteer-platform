"""Organisation opportunities and volunteer registration with private tracking receipts."""
import secrets
import sys
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse
from core import db,e,page,bind_static,read_small_form,limit_submission
TITLE='NGO & Volunteer Platform'
app=FastAPI(title=TITLE,docs_url=None,redoc_url=None,openapi_url=None)
bind_static(app)

def init():
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS opportunities(id INTEGER PRIMARY KEY, organisation TEXT NOT NULL, title TEXT NOT NULL, location TEXT NOT NULL, description TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)')
  c.execute('CREATE TABLE IF NOT EXISTS registrations(id INTEGER PRIMARY KEY, opportunity_id INTEGER NOT NULL REFERENCES opportunities(id), token TEXT UNIQUE NOT NULL, alias TEXT NOT NULL, motivation TEXT NOT NULL, status TEXT NOT NULL DEFAULT "received")')
init()

@app.get('/')
def home(q:str='', page_num:int=1):
 from urllib.parse import urlencode
 if len(q)>100 or page_num<1 or page_num>10000:raise HTTPException(422,'Invalid search or page.')
 pattern='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
 with db() as c:
  args=(pattern,pattern,pattern)
  where="active=1 AND (organisation LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR location LIKE ? ESCAPE '\\')"
  total=c.execute('SELECT COUNT(*) FROM opportunities WHERE '+where,args).fetchone()[0]
  rows=c.execute('SELECT * FROM opportunities WHERE '+where+' ORDER BY id DESC LIMIT 20 OFFSET ?',(*args,(page_num-1)*20)).fetchall()
 cards=''.join(f'<article class="panel"><h2>{e(r["title"])}</h2><p><strong>{e(r["organisation"])}</strong> · {e(r["location"])}</p><p>{e(r["description"])}</p><a class="ggds-button action" href="/join/{r["id"]}">Volunteer</a></article>' for r in rows)
 prev=f'<a href="/?{e(urlencode({"q":q,"page_num":page_num-1}))}">Previous page</a>' if page_num>1 else ''
 nxt=f'<a href="/?{e(urlencode({"q":q,"page_num":page_num+1}))}">Next page</a>' if page_num*20<total else ''
 body=f'<h1>Find a volunteer opportunity</h1><p>Community organisations can publish opportunities. All listings must be verified before public promotion.</p><form method="get" class="panel"><label class="ggds-label" for="q">Search opportunities by organisation, title or location</label><input class="ggds-input" id="q" name="q" value="{e(q)}" maxlength="100"><button class="ggds-button" type="submit">Find volunteer opportunities</button></form><p>{total} matching opportunities. Page {page_num}.</p>'
 body+=('<div class="grid">'+cards+'</div>' if rows else '<p>No matching opportunities published yet.</p>')
 body+=f'<nav aria-label="Volunteer result pages">{prev} &nbsp; {nxt}</nav>' if prev or nxt else ''
 return page('Volunteer opportunities',body,app_title=TITLE)

@app.get('/join/{id}')
def join_form(id:int):
 with db() as c: r=c.execute('SELECT * FROM opportunities WHERE id=? AND active=1',(id,)).fetchone()
 if not r: raise HTTPException(404)
 return page('Join opportunity',f'''<h1>Volunteer: {e(r['title'])}</h1><p>{e(r['organisation'])} · {e(r['location'])}</p><form method="post" action="/join/{id}" class="panel stack">
 <label class="ggds-label" for="alias">Your reference name</label><input class="ggds-input" id="alias" name="alias" minlength="2" maxlength="80" required><p class="hint">Use test names during development. No verified organisation will contact you from this prototype.</p>
 <label class="ggds-label" for="motivation">How can you help?</label><textarea class="ggds-textarea" id="motivation" name="motivation" minlength="10" maxlength="1000" required></textarea>
 <button class="ggds-button" type="submit">Register interest</button></form>''',app_title=TITLE)

@app.post('/join/{id}')
async def join(id:int,request:Request):
 f=await read_small_form(request)
 alias=str(f.get('alias','')).strip();motivation=str(f.get('motivation','')).strip()
 if not (2<=len(alias)<=80) or not (10<=len(motivation)<=1000): raise HTTPException(422,'Check the reference name and motivation, then try again.')
 limit_submission(request, "join")
 token=secrets.token_urlsafe(24)
 with db() as c:
  if not c.execute('SELECT 1 FROM opportunities WHERE id=? AND active=1',(id,)).fetchone(): raise HTTPException(404)
  c.execute('INSERT INTO registrations(opportunity_id,token,alias,motivation) VALUES(?,?,?,?)',(id,token,alias,motivation))
 return RedirectResponse('/track/'+token,status_code=303)

@app.get('/track/{token}')
def track(token:str):
 if len(token)>100: raise HTTPException(404)
 with db() as c:r=c.execute('SELECT a.*,o.title FROM registrations a JOIN opportunities o ON a.opportunity_id=o.id WHERE a.token=?',(token,)).fetchone()
 if not r: raise HTTPException(404)
 return page('Registration status',f'<h1>Registration received</h1><p>Keep this link private.</p><div class="panel"><h2>{e(r["title"])}</h2><p><strong>Status:</strong> {e(r["status"])}</p></div>',app_title=TITLE)

if __name__=='__main__' and len(sys.argv)>=2:
 if sys.argv[1]=='add' and len(sys.argv)==6:
  with db() as c:c.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',tuple(sys.argv[2:6]));print('Opportunity added')
 else:print('Usage: python app.py add ORGANISATION TITLE LOCATION DESCRIPTION')
