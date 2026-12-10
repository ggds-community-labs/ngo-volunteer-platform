"""Organisation opportunities and volunteer registration with private tracking receipts."""
import secrets
import sys
from urllib.parse import urlencode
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

CAUSES = ("Education", "Environment", "Accessibility", "Community")
COMMITMENTS = ("One-off", "Weekly", "Flexible")
PAGE_SIZE = 20

SYNTHETIC = (
    ("Fictional Civic Circle", "Practice Reading Club", "Demo District", "Help a fictional reading circle prepare its weekly story and games session.", "Education", "Weekly", "2 hours per week"),
    ("Fictional Shore Network", "Shoreline Steward Day", "Demo Coast", "Practice the sign-up flow for a sample coastal clean-up and sorting workshop.", "Environment", "One-off", "3-hour session"),
    ("Fictional Neighbour Lab", "Access Notes Walkthrough", "Demo Central", "Review a fictional community centre route for signage and accessibility.", "Accessibility", "One-off", "90 minutes"),
    ("Fictional Civic Circle", "Stories and Supplies Desk", "Demo District", "Help arrange practice books, activity kits and sign-in materials for a mock library.", "Education", "Flexible", "Choose an available slot"),
    ("Fictional Shade Guild", "Shade Tree Check-in", "Demo Park", "Try a mock outdoor role checking the condition of newly planted shade trees.", "Environment", "Weekly", "1 hour per week"),
    ("Fictional Neighbour Lab", "Welcome Desk Buddy", "Demo Central", "Practice greeting visitors and pointing them toward fictional community services.", "Community", "Flexible", "2–4 hours per month"),
)

def seed_preview():
    """Only call for synthetic previews; standalone production starts empty."""
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS opportunity_facts(
            opportunity_id INTEGER PRIMARY KEY REFERENCES opportunities(id),
            cause TEXT NOT NULL, commitment TEXT NOT NULL, schedule TEXT NOT NULL)""")
        for org, title, location, description, cause, commitment, schedule in SYNTHETIC:
            row = conn.execute("SELECT id FROM opportunities WHERE organisation=? AND title=?", (org,title)).fetchone()
            row_id = row["id"] if row else conn.execute(
                "INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)",
                (org,title,location,description)).lastrowid
            conn.execute("INSERT OR IGNORE INTO opportunity_facts VALUES(?,?,?,?)", (row_id,cause,commitment,schedule))

def catalogue(conn):
    # Older preview snapshots and existing installs need no destructive migration.
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='opportunity_facts'").fetchone():
        return """(SELECT o.*, coalesce(f.cause,'Community') AS cause,
                  coalesce(f.commitment,'Flexible') AS commitment,
                  coalesce(f.schedule,'Confirm with the organisation') AS schedule
                  FROM opportunities o LEFT JOIN opportunity_facts f ON o.id=f.opportunity_id)"""
    return """(SELECT o.*, 'Community' AS cause, 'Flexible' AS commitment,
              'Confirm with the organisation' AS schedule FROM opportunities o)"""

def options(values, selected):
    return '<option value="">Any</option>' + ''.join(
        f'<option{" selected" if v == selected else ""}>{e(v)}</option>' for v in values)

def tag(label):
    return f'<span class="ggds-tag">{e(label)}</span>'

def opportunity(id):
    with db() as conn:
        return conn.execute("SELECT * FROM " + catalogue(conn) + " WHERE id=? AND active=1", (id,)).fetchone()

def cards(rows):
    return ''.join(f"""
    <article class="opportunity-card">
      <div class="role-meta">{tag(r["cause"])}<span>{e(r["commitment"])}</span></div>
      <h3><a href="/opportunities/{r["id"]}">{e(r["title"])}</a></h3>
      <p class="byline">{e(r["organisation"])} · {e(r["location"])}</p>
      <p>{e(r["description"])}</p>
      <div class="role-actions"><small>{e(r["schedule"])}</small>
      <a class="ggds-button ggds-button--secondary action" href="/join/{r["id"]}">Volunteer</a></div>
    </article>""" for r in rows)

@app.get('/')
def home(q:str='', page_num:int=1, cause:str='', commitment:str=''):
    if len(q)>100 or page_num<1 or page_num>10000 or cause not in ("",*CAUSES) or commitment not in ("",*COMMITMENTS):
        raise HTTPException(422,'Invalid search, cause, commitment or page.')
    pattern='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
    where=["active=1", "(organisation LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR location LIKE ? ESCAPE '\\')"]
    args=[pattern,pattern,pattern]
    if cause:
        where.append("cause=?")
        args.append(cause)
    if commitment:
        where.append("commitment=?")
        args.append(commitment)
    with db() as conn:
        source=catalogue(conn)
        predicate=' AND '.join(where)
        total=conn.execute("SELECT COUNT(*) FROM "+source+" WHERE "+predicate,args).fetchone()[0]
        rows=conn.execute("SELECT * FROM "+source+" WHERE "+predicate+" ORDER BY id DESC LIMIT ? OFFSET ?",
                          (*args,PAGE_SIZE,(page_num-1)*PAGE_SIZE)).fetchall()
        stats=conn.execute("SELECT count(*) n,count(DISTINCT organisation) teams,count(DISTINCT cause) causes FROM "+source+" WHERE active=1").fetchone()
    def result_page(n):
        return '/?'+e(urlencode(dict(q=q,cause=cause,commitment=commitment,page_num=n)))+'#results'
    prev=f'<a href="{result_page(page_num-1)}">Previous page</a>' if page_num>1 else ''
    nxt=f'<a href="{result_page(page_num+1)}">Next page</a>' if page_num*PAGE_SIZE<total else ''
    causes=''.join(f'<a href="/?{e(urlencode(dict(cause=v)))}#results">{e(v)}</a>' for v in CAUSES)
    body=f"""
    <section class="volunteer-hero">
      <div><p class="eyebrow">COMMUNITY VOLUNTEERING DIRECTORY</p>
      <h1>Find a volunteer opportunity</h1>
      <p>Find a cause you care about, see what the role asks of you, and register interest with a private receipt.</p>
      <nav class="cause-nav" aria-label="Browse by cause">{causes}</nav></div>
      <dl class="directory-stats">
       <div><dt>Open roles</dt><dd>{stats['n']}</dd></div>
       <div><dt>Organisations</dt><dd>{stats['teams']}</dd></div>
       <div><dt>Causes listed</dt><dd>{stats['causes']}</dd></div>
      </dl>
    </section>
    <section id="results" class="catalogue" aria-labelledby="catalogue-title">
      <h2 id="catalogue-title">Explore opportunities</h2>
      <form method="get" action="/" class="panel filter-grid">
        <div class="search"><label class="ggds-label" for="q">Search opportunities by organisation, title or location</label>
        <input class="ggds-input" id="q" name="q" value="{e(q)}" maxlength="100"></div>
        <div><label class="ggds-label" for="cause">Cause</label><select class="ggds-select" id="cause" name="cause">{options(CAUSES,cause)}</select></div>
        <div><label class="ggds-label" for="commitment">Time commitment</label><select class="ggds-select" id="commitment" name="commitment">{options(COMMITMENTS,commitment)}</select></div>
        <button class="ggds-button" type="submit">Find volunteer opportunities</button>
      </form>
      <div class="results-meta"><p>{total} matching opportunities. Page {page_num}.</p><a href="/#results">Clear filters</a></div>
      {('<div class="grid">'+cards(rows)+'</div>') if rows else '<div class="panel"><h3>No matching opportunities</h3><p>Try a nearby location, another cause or a more flexible commitment.</p></div>'}
      {f'<nav class="pager" aria-label="Volunteer result pages">{prev} {nxt}</nav>' if prev or nxt else ''}
    </section>
    <aside class="trust-strip"><h2>Know before you volunteer</h2><p>A listing does not imply verification or endorsement. Confirm current needs and accessibility with the organisation before attending. Private test listings are fictional.</p></aside>"""
    return page('Volunteer opportunities',body,app_title=TITLE)

@app.get('/opportunities/{id}')
def detail(id:int):
    r=opportunity(id)
    if not r:
        raise HTTPException(404)
    org='/organisations/?'+e(urlencode(dict(name=r["organisation"])))
    return page('Opportunity details',f"""
    <nav aria-label="Breadcrumb"><a href="/#results">All opportunities</a></nav>
    <section class="detail-head">{tag(r["cause"])}<h1>{e(r["title"])}</h1>
    <p><a href="{org}">{e(r["organisation"])}</a> · {e(r["location"])}</p></section>
    <div class="detail-grid"><article><h2>About this role</h2><p>{e(r["description"])}</p>
    <h2>What happens next</h2><ol><li>Register interest with a reference name and note.</li>
    <li>Save the private receipt to check status.</li><li>Confirm practical arrangements with the organisation.</li></ol></article>
    <aside class="panel role-summary"><h2>At a glance</h2><dl><dt>Commitment</dt><dd>{e(r["commitment"])} · {e(r["schedule"])}</dd>
    <dt>Location</dt><dd>{e(r["location"])}</dd><dt>Organisation status</dt><dd>Verification not confirmed</dd></dl>
    <a class="ggds-button action" href="/join/{id}">Volunteer</a></aside></div>""",app_title=TITLE)

@app.get('/organisations/')
def organisation(name:str=''):
    if len(name)>180:
        raise HTTPException(422,'Organisation name is too long.')
    with db() as conn:
        rows=conn.execute("SELECT * FROM "+catalogue(conn)+" WHERE organisation=? AND active=1 ORDER BY id DESC LIMIT 20", (name,)).fetchall()
    if not rows:
        raise HTTPException(404)
    return page('Organisation profile',f"""
    <nav aria-label="Breadcrumb"><a href="/#results">All opportunities</a></nav>
    <section class="detail-head"><p class="eyebrow">ORGANISATION PROFILE</p><h1>{e(name)}</h1>
    <p>{tag('Verification not confirmed')} Public catalogue only; not an endorsement.</p></section>
    <h2>Current volunteering opportunities</h2><div class="grid">{cards(rows)}</div>""",app_title=TITLE)

def registration_form(r, alias='', motivation='', errors=None):
    errors=errors or {}
    def error(field):
        return f'<p class="ggds-error-message" id="{field}-error">{errors[field]}</p>' if field in errors else ''
    def invalid(field):
        return f' aria-invalid="true" aria-describedby="{field}-error"' if field in errors else ''
    summary='<section class="ggds-error-summary" role="alert"><h2 class="ggds-error-summary__title">Check your registration</h2><ul class="ggds-error-summary__list">'+''.join(
        f'<li><a href="#{field}">{message}</a></li>' for field,message in errors.items())+'</ul></section>' if errors else ''
    response=page('Join opportunity',f"""
    <nav aria-label="Breadcrumb"><a href="/opportunities/{r['id']}">Back to opportunity</a></nav>
    <div class="registration-head"><p class="eyebrow">EXPRESS INTEREST</p><h1>Volunteer: {e(r["title"])}</h1>
    <p>{e(r["organisation"])} · {e(r["location"])}</p></div>
    {summary}
    <div class="detail-grid"><form method="post" action="/join/{r['id']}" class="panel stack">
    <label class="ggds-label" for="alias">Your reference name</label>{error('alias')}
    <input class="ggds-input" id="alias" name="alias" minlength="2" maxlength="80" value="{e(alias)}" required{invalid('alias')}>
    <label class="ggds-label" for="motivation">How can you help?</label>{error('motivation')}
    <textarea class="ggds-textarea" id="motivation" name="motivation" minlength="10" maxlength="1000" required{invalid('motivation')}>{e(motivation)}</textarea>
    <button class="ggds-button" type="submit">Register interest</button></form>
    <aside class="panel"><h2>Before you send</h2><p>Use a fictional reference name in previews. Do not submit phone numbers, addresses or sensitive information.</p>
    <p>Registering interest is not a commitment. Your receipt is private.</p></aside></div>""",app_title=TITLE)
    if errors:
        response.status_code=422
    return response

@app.get('/join/{id}')
def join_form(id:int):
    r=opportunity(id)
    if not r:
        raise HTTPException(404)
    return registration_form(r)

@app.post('/join/{id}')
async def join(id:int,request:Request):
 f=await read_small_form(request)
 alias=str(f.get('alias','')).strip();motivation=str(f.get('motivation','')).strip()
 r=opportunity(id)
 if not r: raise HTTPException(404)
 errors={}
 if not 2<=len(alias)<=80: errors['alias']='Enter a reference name with 2 to 80 characters.'
 if not 10<=len(motivation)<=1000: errors['motivation']='Enter a note with 10 to 1,000 characters.'
 if errors: return registration_form(r,alias[:80],motivation[:1000],errors)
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
 if sys.argv[1]=='seed-preview' and len(sys.argv)==2:
  seed_preview()
  print('Synthetic opportunities prepared; use only in preview databases')
 elif sys.argv[1]=='add' and len(sys.argv)==6:
  with db() as c:c.execute('INSERT INTO opportunities(organisation,title,location,description) VALUES(?,?,?,?)',tuple(sys.argv[2:6]));print('Opportunity added')
 else:print('Usage: python app.py add ORGANISATION TITLE LOCATION DESCRIPTION | seed-preview')
