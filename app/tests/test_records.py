import io
import secrets
from unittest.mock import patch

import pytest
from app import app, initialize, Image

record = dict(equipment='送水ポンプ', day='2026-12-01', result='正常', notes='確認済')
url = '/records/1'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, 'DATABASE', tmp_path/'test.db')
    monkeypatch.setitem(app.config, 'TESTING', True)
    monkeypatch.delenv('SMTP_HOST', raising=False)
    c = app.test_client()
    c.accounts = {}
    for name in ['staff1','staff2','admin']:
        c.accounts[name] = secrets.token_hex()
        monkeypatch.setenv(name.upper()+'_PASSWORD', c.accounts[name])
    initialize()
    return c


def post(c, path, **fields):
    with c.session_transaction() as s:
        fields['csrf'] = s['csrf']
    return c.post(path, data=fields)


def sign_in(c, name):
    assert c.get('/login').status_code == 200
    assert post(c, '/login', name=name, password=c.accounts[name]).status_code == 302


def test_access(client):
    c = client
    assert c.get('/api/records').status_code == 302
    sign_in(c,'staff1')
    assert c.get('/new').status_code == 200
    data = io.BytesIO()
    Image.new('RGB',(2000,800)).save(data,'PNG')
    data.seek(0)
    assert post(c,'/new',**record,photo=(data,'../test.png')).status_code == 302
    assert b'<img' in c.get(url).data
    assert c.get(url+'/edit').status_code == 200
    assert post(c,url+'/edit',**dict(record,notes='修正')).status_code == 302
    assert '修正' in c.get(url).text
    assert len(c.get('/api/records?q=ポンプ').json) == 1
    assert c.get('/api/records?q=空調').json == []
    assert post(c,url+'/delete').status_code == 403
    assert post(c,'/logout').status_code == 302
    assert c.get(url+'/photo').status_code == 302
    sign_in(c,'staff2')
    assert c.get('/api/records').json == []
    assert record['equipment'] not in c.get('/').text
    for path in [url,url+'/edit',url+'/photo','/admin']:
        assert c.get(path).status_code == 403
    assert post(c,url+'/edit',**record).status_code == 403
    sign_in(c,'admin')
    assert record['equipment'] in c.get('/admin').text
    im = Image.open(io.BytesIO(c.get(url+'/photo').data))
    assert im.format == 'JPEG' and im.size == (1600,640)
    assert c.post(url+'/delete').status_code == 403
    assert post(c,url+'/delete').status_code == 302
    assert c.get(url).status_code == 404


def test_validation(client):
    sign_in(client,'staff1')
    for name,data,status in [('a.png',b'fake',400),('a.txt',b'abc',400),
                             ('big.jpg',bytes(2097153),413)]:
        assert post(client,'/new',**record,photo=(io.BytesIO(data),name)).status_code == status
    assert post(client,'/new',**dict(record,result='不明')).status_code == 400
    assert client.get('/api/records').json == []


def test_alert(client,monkeypatch):
    sign_in(client,'staff1')
    with patch('app.smtplib.SMTP') as smtp:
        send = smtp.return_value.__enter__.return_value.send_message
        post(client,'/new',**record)
        send.assert_not_called()
        post(client,url+'/edit',**dict(record,result='異常'))
        assert 'メール未送信' in client.get(url).text
        assert post(client,url+'/retry').status_code == 403
        sign_in(client,'admin')
        for k,v in dict(SMTP_HOST='mail.invalid',SMTP_PORT='587',SMTP_USER='',
                        SMTP_FROM='app@example.invalid',ADMIN_EMAIL='admin@example.invalid').items():
            monkeypatch.setenv(k,v)
        post(client,url+'/retry')
        send.assert_called_once()
        assert send.call_args.args[0]['To'] == 'admin@example.invalid'
        assert 'メール未送信' not in client.get(url).text
        sign_in(client,'staff2')
        post(client,'/new',**dict(record,result='異常'))
        assert send.call_count == 2
