from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run, Popen, DEVNULL
from io import BytesIO
import time, secrets, socket
import pymysql
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from app import create_app

def files():
    pdf = PdfWriter()
    page = pdf.add_blank_page(300,300)
    font = DictionaryObject({NameObject('/'+k):NameObject('/'+v) for k,v in
                             [('Type','Font'),('Subtype','Type1'),('BaseFont','Helvetica')]})
    page['/Resources'][NameObject('/Font')] = DictionaryObject({NameObject('/F1'):font})
    stream = DecodedStreamObject()
    stream.set_data(b'BT /F1 12 Tf 10 100 Td (planet mercury) Tj ET')
    page[NameObject('/Contents')] = stream
    buf = BytesIO()
    pdf.write(buf)
    doc = Document()
    doc.add_paragraph('planet venus')
    word = BytesIO()
    doc.save(word)
    return [buf.getvalue(), b'planet saturn',word.getvalue()]

def check(port,db,cloud,tmpdir):
    schema = "smoke_cloud" if cloud else "smoke_local"
    with db.cursor() as c:
        c.execute('CREATE DATABASE ' + schema)
        c.execute('USE ' + schema)
        source = Path('database/railway.sql' if cloud else 'database/schema.sql').read_text()
        for statement in source[source.index('CREATE TABLE'):].split(';'):
            if statement.strip():
                c.execute(statement)
        c.execute('SHOW TABLES')
        assert len(c.fetchall()) == (5 if cloud else 4)
    config = dict(TESTING=True,CLOUD=cloud,MYSQL_HOST='127.0.0.1',
        MYSQL_PORT=port,MYSQL_DATABASE=schema,MYSQL_USER='root',MYSQL_PASSWORD='',
        MYSQL_TLS={},SECRET_KEY=secrets.token_hex(32))
    app = create_app(config)
    app.instance_path = tmpdir
    pwd = secrets.token_urlsafe(20)
    def post(client,path,**data):
        with client.session_transaction() as s:
            data['csrf_token']=s['csrf_token']
        return client.post(path,data=data)
    def login(name,admin=False):
        client=app.test_client()
        client.get('/login')
        if not admin:
            assert post(client,'/register',username=name,fullname=name,email=name+'@example.invalid',
                        password=pwd,confirm_password=pwd,role='admin').status_code==303
        assert post(client,'/login',username=name,password=pwd).status_code==302
        assert client.get('/admin').status_code==(200 if admin else 403)
        return client
    assert app.test_cli_runner().invoke(args=['create-admin','manager'],input=pwd+'\n'+pwd+'\n').exit_code==0
    login('manager',True)
    a,b=login('alice'),login('bob')
    data=files()
    names=['alpha.pdf','beta.txt','gamma.docx']
    assert post(a,'/documents',document=[(BytesIO(x),n) for x,n in zip(data,names)]).status_code==200
    assert b"<dd>3</dd>" in a.get("/").data
    assert b"beta.txt" not in b.get("/").data
    second = create_app(config)
    second.instance_path = tmpdir
    other = second.test_client()
    other.get("/login")
    assert post(other, "/login", username="alice", password=pwd).status_code == 302
    for i,raw in enumerate(data,1):
        assert other.get(f"/documents/{i}/download").data == raw
        url=f'/documents/{i}'
        assert a.get(url+'/download').data==raw
        assert b.get(url).status_code==404 and b.get(url+'/download').status_code==404
        assert post(b,url+'/delete').status_code==303
        assert a.get(url).status_code==200
    for client in [a,b]:
        for r in [client.get('/search?q=planet'),post(client,'/chat',question='planet saturn'),client.get('/summary?document_id=2')]:
            assert r.status_code==200 and (b'beta.txt' in r.data)==(client is a)
    dashboard = a.get("/")
    assert dashboard.status_code == 200 and dashboard.data.count(b"<dd>1</dd>") == 2
    assert a.post('/documents/1/delete').status_code==303
    assert a.get('/documents/1/download').data==data[0]
    for i in range(1,4):
        assert post(a,f'/documents/{i}/delete').status_code==303
    with db.cursor() as c:
        tables = ["documents", "document_chunks"]
        if cloud:
            tables.append("document_originals")
        for table in tables:
            c.execute('SELECT COUNT(*) FROM '+table)
            assert c.fetchone()==(0,)
    assert post(a, "/logout").status_code == 302 and a.get("/").status_code == 302
    print("PASS isolated MariaDB integration", schema)

if __name__=='__main__':
    root=Path('C:/xampp/mysql/bin')
    with TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        run([root/'mysql_install_db.exe','--datadir='+tmp],check=True,stdout=DEVNULL)
        with Popen([root/'mysqld.exe','--no-defaults','--bind-address=127.0.0.1',
                    '--datadir='+tmp,'--port='+str(port),'--skip-log-bin'],cwd=tmp) as server:
            try:
                for _ in range(30):
                    try:
                        db=pymysql.connect(host='127.0.0.1',port=port,user='root',connect_timeout=1)
                        break
                    except pymysql.Error:
                        time.sleep(.2)
                else:
                    raise RuntimeError('Temporary MariaDB failed')
                with db:
                    for cloud in [False, True]:
                        check(port, db, cloud, tmp)
            finally:
                server.terminate()
