import ast,base64,json,mimetypes,os,tempfile,threading,time,unittest,zipfile,zlib
from pathlib import Path
from flask import Flask,request
from werkzeug.test import Client
from werkzeug.wrappers import Response
ROOT=Path(__file__).resolve().parents[1]
parts=[(ROOT/'payload'/('%02d.bin'%i)).read_bytes() for i in range(6)]
encoded=b''.join(bytes([parts[j][i]]) for i in range(max(map(len,parts))) for j in range(6) if i<len(parts[j]))
SOURCE=zlib.decompress(base64.b85decode(encoded)).decode()
class WebsiteRoutingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old_site=os.environ.pop('HEX_SITE_DIR',None)
  self.data=Path(self.tmp.name);self.app=Flask('website-test')
  @self.app.route('/login',methods=['GET','POST'])
  def login():return ('login accepted',302,{'Location':'/dash/dashboard'}) if request.method=='POST' else 'login page'
  @self.app.route('/sub/<token>')
  def sub(token):return 'subscription '+token
  self.ns={'os':os,'json':json,'_mt':mimetypes,'__file__':str(ROOT/'app.py'),'DATA_DIR':str(self.data),'_SITE_CC':('Cache-Control','public, max-age=600'),'_SITE_PAGES':{},'_FAVICON_SVG':'<svg/>','_SITE_NAME':'Example','_site_404':lambda:'404', '_LOGIN_WINDOW':600,'_LOGIN_MAX':8,'_LOGIN_FAILS':{},'_LOGIN_LOCK':threading.Lock(),'_tm':time}
  tree=ast.parse(SOURCE);names={'_site_dir','_site_read','_PanelGate'}
  selected=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
  assert {x.name for x in selected}==names
  exec(compile(ast.Module(body=selected,type_ignores=[]),'website-routing','exec'),self.ns)
 def tearDown(self):
  if self.old_site is not None:os.environ['HEX_SITE_DIR']=self.old_site
  else:os.environ.pop('HEX_SITE_DIR',None)
  self.tmp.cleanup()
 def client(self,prefix='/dash'):return Client(self.ns['_PanelGate'](self.app.wsgi_app,prefix,'/sub'),Response)
 def test_root_is_site_and_not_panel_redirect(self):
  r=self.client().get('/');self.assertEqual(r.status_code,200);self.assertIn(b'Stillroom',r.data);self.assertNotIn('Location',r.headers);self.assertNotIn(b'/dash/login',r.data)
 def test_default_admin_path_stays_available(self):
  r=self.client().get('/dash/login');self.assertEqual(r.status_code,200);self.assertEqual(r.data,b'login page')
 def test_custom_prefix_admin_alias(self):
  c=self.client('/privatepanel');r=c.get('/dash/login');self.assertEqual(r.status_code,302);self.assertEqual(r.headers['Location'],'/privatepanel/login');self.assertEqual(r.headers['Cache-Control'],'no-store');self.assertEqual(c.get('/privatepanel/login').data,b'login page')
 def test_custom_alias_head(self):
  r=self.client('/privatepanel').head('/dash/login');self.assertEqual(r.status_code,302);self.assertEqual(r.data,b'');self.assertEqual(r.headers['Location'],'/privatepanel/login')
 def test_admin_post_keeps_existing_login_guard(self):
  r=self.client().post('/dash/login',data={'username':'demo','password':'demo'});self.assertEqual(r.status_code,302);self.assertEqual(r.data,b'login accepted')
 def test_subscription_route_is_not_replaced(self):
  r=self.client().get('/sub/test-token');self.assertEqual(r.status_code,200);self.assertEqual(r.data,b'subscription test-token')
 def test_existing_volume_site_takes_precedence(self):
  (self.data/'site').mkdir();(self.data/'site/index.html').write_text('existing custom website')
  self.assertEqual(self.client().get('/').data,b'existing custom website')
 def test_h_logo_and_single_h_badge(self):
  with zipfile.ZipFile(ROOT/'ui.pkg') as z:page=z.read('subscription.html').decode()
  self.assertIn('src="/static/hex-h.png"',page);self.assertIn('aria-label="HEX">H</span>',page)
  self.assertTrue((ROOT/'static/hex-h.png').is_file());self.assertNotIn('aria-label="Fixed V6 theme">V6</span>',page)
if __name__=='__main__':unittest.main()
