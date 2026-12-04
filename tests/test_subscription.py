import ast,base64,json,sqlite3,tempfile,unittest,urllib.parse,uuid,re,zipfile,zlib
from pathlib import Path
from datetime import datetime,timedelta
from flask import Flask,Response,request,jsonify,render_template
from jinja2 import DictLoader
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
parts=[(ROOT/'payload'/('%02d.bin'%i)).read_bytes() for i in range(6)]
packed=b''.join(bytes([parts[j][i]]) for i in range(max(map(len,parts))) for j in range(6) if i<len(parts[j]))
SOURCE=zlib.decompress(base64.b85decode(packed)).decode()
with zipfile.ZipFile(ROOT/'ui.pkg') as archive:TEMPLATE=archive.read('subscription.html').decode()

class Clock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,4,12,0,0,tzinfo=tz)
class V6Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        db=str(Path(self.temp.name)/'test.db')
        con=sqlite3.connect(db)
        con.execute('CREATE TABLE users (uuid TEXT, name TEXT, created_at TEXT, expire_days INTEGER, used_bytes INTEGER, quota_gb REAL, enabled INTEGER)')
        con.execute('INSERT INTO users VALUES (?,?,?,?,?,?,?)',('test-token','unit_user','2026-12-01T12:00:00',30,2180000000,50,1));con.commit();con.close()
        app=Flask('v6-test');app.jinja_loader=DictLoader({'subscription.html':TEMPLATE})
        ns={'app':app,'datetime':Clock,'timedelta':timedelta,'sqlite3':sqlite3,'DB_PATH':db,'base64':base64,'json':json,'uuid':uuid,'urllib':urllib,'Response':Response,'request':request,'jsonify':jsonify,'render_template':render_template,'urlsplit':urlsplit,'SUB_PREFIX':'/original-prefix','VLESS_PATH':'/original-vless','TROJAN_PATH':'/original-trojan','VMESS_PATH':'/original-vmess','XHTTP_PATH':'/original-xhttp','XHTTP_MODE':'auto','XHTTP_AVAILABLE':True,'_qr_svg':lambda x:'<svg>'+x+'</svg>','resolve_public_endpoint':lambda:('unit.invalid',443,True),'build_sub_url':lambda token:'https://unit.invalid/original-prefix/'+token,'_is_browser_ua':lambda _:True}
        tree=ast.parse(SOURCE)
        for node in tree.body:
            if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id.startswith('_'):
                try:ns[node.targets[0].id]=ast.literal_eval(node.value)
                except (ValueError,TypeError):pass
        names={'get_db','is_user_active','_enc','_vless_link','_trojan_link','_vmess_link','make_all_configs','make_fake_config','get_subscription_header','_build_subscription_payload','_raw_subscription_response','_load_user','_hex_subscription_data','subscription_stats','subscription_config_qr','subscription_raw','subscription'}
        selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in selected},names)
        exec(compile(ast.Module(body=selected,type_ignores=[]),'v6-route-functions','exec'),ns)
        self.ns=ns;self.client=app.test_client();self.db=db
    def tearDown(self):self.temp.cleanup()
    def data(self,response):return json.loads(re.search(r'<script id="jx-data"[^>]*>(.*?)</script>',response.data.decode(),re.S)[1])
    def test_browser_template_adapter(self):
        r=self.client.get('/original-prefix/test-token?view=1',headers={'Accept':'text/html'})
        self.assertEqual(r.status_code,200);d=self.data(r)
        self.assertEqual(d['username'],'unit_user');self.assertEqual(d['used'],2180000000);self.assertEqual(d['limit'],50*1024**3);self.assertEqual(d['status'],'active');self.assertEqual(len(d['links']),5)
        self.assertEqual(d['stats_url'],'https://unit.invalid/original-prefix/test-token/stats')
        self.assertIn('<html lang="en" dir="ltr">',r.data.decode());self.assertIn('id="hx-language"',r.data.decode());self.assertIn('>فارسی</button>',r.data.decode());self.assertNotIn('/hex-static/',r.data.decode())
    def test_farsi_parameter_keeps_html_and_user(self):
        r=self.client.get('/original-prefix/test-token?view=1&lang=fa',headers={'Accept':'text/html'})
        self.assertEqual(r.status_code,200);self.assertEqual(self.data(r)['username'],'unit_user')
    def test_raw_names_and_original_paths(self):
        r=self.client.get('/original-prefix/test-token?raw=1');self.assertEqual(r.status_code,200)
        links=base64.b64decode(r.data).decode().splitlines();self.assertEqual(len(links),5)
        self.assertTrue(all(x.endswith('#HEX') for x in links))
        self.assertIn('path=%2Foriginal-vless',links[0]);self.assertIn('path=%2Foriginal-xhttp',links[1])
        self.assertEqual(base64.b64decode(r.headers['Profile-Title'].split(':',1)[1]),b'HEX')
    def test_plain_and_raw_endpoints(self):
        r=self.client.get('/original-prefix/test-token?plain=1');self.assertTrue(r.data.decode().splitlines()[0].endswith('#HEX'))
        r=self.client.get('/original-prefix/test-token/raw');self.assertEqual(len(base64.b64decode(r.data).decode().splitlines()),5)
    def test_stats(self):
        r=self.client.get('/original-prefix/test-token/stats');self.assertEqual(r.json['status'],'ok');self.assertTrue(r.json['active']);self.assertEqual(r.json['quota_gb'],50)
    def test_qr_config_label(self):
        r=self.client.get('/original-prefix/test-token/qr/1.svg');self.assertEqual(r.status_code,200);self.assertIn(b'#HEX',r.data)
    def test_disabled_user(self):
        con=sqlite3.connect(self.db);con.execute('UPDATE users SET enabled=0');con.commit();con.close()
        r=self.client.get('/original-prefix/test-token?view=1',headers={'Accept':'text/html'});d=self.data(r)
        self.assertEqual(d['status'],'disabled');self.assertEqual(len(d['links']),1);self.assertTrue(d['links'][0].endswith('#HEX'))
    def test_expired_user(self):
        con=sqlite3.connect(self.db);con.execute('UPDATE users SET expire_days=1');con.commit();con.close()
        r=self.client.get('/original-prefix/test-token?view=1',headers={'Accept':'text/html'});self.assertEqual(self.data(r)['status'],'expired')
    def test_limited_user(self):
        con=sqlite3.connect(self.db);con.execute('UPDATE users SET used_bytes=?',(60*1024**3,));con.commit();con.close()
        r=self.client.get('/original-prefix/test-token?view=1',headers={'Accept':'text/html'});self.assertEqual(self.data(r)['status'],'limited')
    def test_unknown_user(self):
        self.assertEqual(self.client.get('/original-prefix/missing?view=1').status_code,404)
    def test_config_builder_names(self):
        for func,args in [('_vless_link',('test-id','unit.invalid',443,'/ws','HEX')),('_trojan_link',('test-id','unit.invalid',443,'/ws','HEX')),('_vmess_link',('test-id','unit.invalid',443,'/ws','HEX'))]:
            link=self.ns[func](*args)
            if link.startswith('vmess://'):self.assertEqual(json.loads(base64.b64decode(link[8:]))['ps'],'HEX')
            else:self.assertTrue(link.endswith('#HEX'))
if __name__=='__main__':unittest.main()
