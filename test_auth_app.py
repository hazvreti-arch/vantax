import tempfile, unittest
from pathlib import Path
import app as module

class AuthFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        module.app.config['TESTING']=True
        self.client=module.app.test_client()
    def tearDown(self): self.tmp.cleanup()
    def test_auth_gate_and_register_login_logout(self):
        self.assertEqual(self.client.get('/').status_code,200)
        self.assertEqual(self.client.get('/api/tasks').status_code,401)
        r=self.client.post('/auth/register',json={'username':'vanta_test','password':'safe-pass-123'})
        self.assertEqual(r.status_code,201)
        self.assertEqual(self.client.get('/api/tasks').status_code,200)
        self.client.post('/auth/logout')
        self.assertEqual(self.client.get('/api/tasks').status_code,401)
        self.assertEqual(self.client.post('/auth/login',json={'username':'vanta_test','password':'safe-pass-123'}).status_code,200)
    def test_duplicate_and_short_password_rejected(self):
        self.client.post('/auth/register',json={'username':'vanta_dup','password':'safe-pass-123'})
        self.assertEqual(self.client.post('/auth/register',json={'username':'vanta_dup','password':'safe-pass-123'}).status_code,400)
        self.assertEqual(self.client.post('/auth/register',json={'username':'short','password':'123'}).status_code,400)

if __name__=='__main__': unittest.main()
