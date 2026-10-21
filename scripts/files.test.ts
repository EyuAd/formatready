import test from 'node:test';
import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import {verifyCapability} from '../api/files.ts';
const secret = 'synthetic-test-secret';
const now = 1000000;
function cap(overrides: Record<string, unknown> = {}): string {
  const payload = {path:'pending/12345678-1234-1234-1234-123456789abc/original.docx',op:'put',size:5000000,exp:1100,...overrides};
  const encoded=Buffer.from(JSON.stringify(payload)).toString('base64url');
  return encoded+'.'+createHmac('sha256',secret).update(encoded).digest('hex');
}
test('grant supports a document larger than the function payload limit', () => assert.equal(verifyCapability(cap(),secret,now).size,5000000));
test('tampered, expired, oversized, wrong-path grants fail closed', () => {
  for (const token of [cap()+'a',cap({exp:999}),cap({size:21000000}),cap({path:'../original.docx'}),cap({path:'12345678-1234-1234-1234-123456789abc/original.docx'})])
    assert.throws(() => verifyCapability(token,secret,now));
  assert.throws(() => verifyCapability(cap(),'wrong-secret',now));
});
