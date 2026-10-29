"""HTTP acceptance test using only synthetic data and public application routes."""
import argparse
import hashlib
import html as html_module
import http.cookiejar
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class Client:
    def __init__(self, base, oidc=None):
        self.base = base.rstrip('/')
        self.oidc = oidc
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), NoRedirect())
    def request(self, path, data=None, json_body=False, csrf=None):
        quiet = path.endswith('/status/')
        if not quiet:
            print('Request', 'POST' if data is not None else 'GET', path.split('?')[0], flush=True)
        headers = {}
        if self.oidc:
            headers['x-vercel-trusted-oidc-idp-token'] = self.oidc
        if data is not None:
            data = (json.dumps(data) if json_body else urllib.parse.urlencode(data)).encode()
            headers['Content-Type'] = 'application/json' if json_body else 'application/x-www-form-urlencoded'
        if csrf:
            headers['X-CSRFToken'] = csrf
        headers['Referer'] = self.base + path
        try:
            response = self.opener.open(urllib.request.Request(self.base+path,data=data,headers=headers),timeout=120)
        except urllib.error.HTTPError as response_error:
            response = response_error
        body = response.read()
        if not quiet:
            print('Response', response.status, flush=True)
        return response.status, dict(response.headers), body
    def page(self,path):
        status,_,body=self.request(path)
        assert status==200,(path,status)
        return body.decode()
    def form(self,path,values):
        html=self.page(path)
        token=re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"',html).group(1)
        return self.request(path,{**values,'csrfmiddlewaretoken':token})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',required=True)
    parser.add_argument('--production',action='store_true')
    parser.add_argument('--large',action='store_true')
    parser.add_argument('--template-name',help='Exact template name to exercise instead of the first available template')
    args=parser.parse_args()
    oidc=None if args.production else dotenv_values(ROOT/'.env.vercel.local').get('VERCEL_OIDC_TOKEN')
    client=Client(args.url,oidc)
    username='acceptance-'+secrets.token_hex(6)
    password=secrets.token_urlsafe(24)
    status,_,_=client.form('/accounts/signup/',{'username':username,'email':username+'@example.invalid','password1':password,'password2':password})
    assert status==302,('signup',status)
    print('Signup and session passed:',username,flush=True)
    html=client.page('/documents/new/')
    csrf=re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"',html).group(1)
    key=re.search(r'name="submission_key" value="([^"]+)"',html).group(1)
    template=re.search(r'<option value="([0-9]+)"',html).group(1)
    if args.template_name:
        options=re.findall(r'<option value="([0-9]+)"[^>]*>(.*?)</option>',html,re.S)
        matches=[value for value,label in options if html_module.unescape(label).split(' · v')[0]==args.template_name]
        assert len(matches)==1, 'Requested template must be uniquely available'
        template=matches[0]
    if args.large:
        content=(ROOT/'.vercel/large-upload.docx').read_bytes()
        status,_,body=client.request('/uploads/prepare/',{'submission_key':key,'template':template,'name':'synthetic-large.docx','size':len(content)},True,csrf)
        assert status==200,('prepare',status)
        grant=json.loads(body)
        status,_,body=client.request('/api/files',{'capability':grant['capability']},True,csrf)
        assert status==200,('grant',status)
        upload_url=json.loads(body)['url']
        req=urllib.request.Request(upload_url,content,{'Content-Type':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'},method='PUT')
        with urllib.request.urlopen(req,timeout=120) as response:
            assert response.status==200
        status,_,body=client.request('/uploads/finish/',{'intent':grant['intent']},True,csrf)
        assert status==200,('finish',status)
        order_path=json.loads(body)['redirect']
        print('Direct private upload passed:',len(content),'bytes',flush=True)
    else:
        status,headers,_=client.request('/documents/new/',{'csrfmiddlewaretoken':csrf,'submission_key':key,'template':template,'sample':'1'})
        assert status==302,('sample',status)
        order_path=headers['Location']
    order_id=order_path.split('/')[2]
    (ROOT/'.vercel/last-acceptance.json').write_text(json.dumps({'url':args.url,'username':username,'order_id':order_id}))
    def wait_for(expected):
        last=None
        for _ in range(90):
            status,_,body=client.request(order_path+'status/')
            assert status==200
            state=json.loads(body)['status']
            if state!=last:
                print('Processing state:',state,flush=True)
                last=state
            if state==expected:
                return
            assert state not in ('failed','manual_review','deleted'),state
            time.sleep(3)
        raise AssertionError('Queue did not complete before deadline')
    wait_for('headings')
    html=client.page(order_path+'headings/')
    values={'title':'Hosted acceptance test','student_name':'Synthetic Student','university':'Example Institute QA','faculty':'Example School','department':'Example Department','programme':'Example Programme','student_id':'QA/001','supervisor':'Example Supervisor','submission_date':'2026-10-24','confirm_headings':'on'}
    for name,options in re.findall(r'<select name="(heading_[^"]+)"[^>]*>(.*?)</select>',html,re.S):
        values[name]=re.search(r'<option value="([0-9])"[^>]*selected',options).group(1)
    status,_,_=client.form(order_path+'headings/',values)
    assert status==302,('headings',status)
    wait_for('ready')
    status,_,body=client.request(order_path+'preview/0/')
    assert status==200 and body.startswith(b'\x89PNG')
    print('Hosted queue, formatting and PDF preview passed',flush=True)
    assert client.request(order_path+'download/docx/')[0]==403
    assert Client(args.url,oidc).request(order_path+'download/original/')[0]==302
    print('Unpaid and anonymous download gates passed',flush=True)
    if args.production:
        status,_,_=client.form(order_path+'payment/',{'transfer_reference':'SYNTHETIC-QA-NO-MONEY','confirm':'on'})
        assert status==302
        admin=Client(args.url,oidc)
        credentials=dotenv_values(ROOT/'.env.admin.local')
        assert admin.form('/accounts/login/',{'username':credentials['ADMIN_USERNAME'],'password':credentials['ADMIN_PASSWORD']})[0]==302
        assert admin.form(f'/staff/{order_id}/verify/',{'decision':'paid','independent_check':'yes','note':'Synthetic demonstration approval. No money transferred.'})[0]==302
        for kind in ('docx','pdf'):
            status,headers,_=client.request(order_path+f'download/{kind}/')
            assert status==302
            status,headers,_=client.request(headers['Location'])
            assert status==302
            # Fetch the short-lived Blob URL without sending application cookies or OIDC headers.
            with urllib.request.urlopen(headers['Location'],timeout=120) as response:
                data=response.read()
            assert data.startswith(b'PK\x03\x04' if kind=='docx' else b'%PDF-')
            print(kind,'download passed:',len(data),'bytes; sha256',hashlib.sha256(data).hexdigest(),flush=True)
        assert client.form(order_path+'delete/',{'confirm':'yes'})[0]==302
        assert client.request(order_path+'download/original/')[0]==404
        print('Payment audit, download delivery and deletion passed',flush=True)
    print('ACCEPTANCE PASSED',flush=True)

if __name__=='__main__':
    main()
