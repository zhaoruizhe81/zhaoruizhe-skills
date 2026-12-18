import test from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { createVault } from '../src/vault.js';

const db = { home: '/mock/学生' };
const value = { username: '模拟账号', password: ' 空格\n"\\🔑 ' };
const failure = { message: '系统钥匙串操作失败' };

test('凭据按目录和引用隔离，覆盖和重复删除只影响指定条目', async () => {
  const records = new Map();
  const vault = createVault((service, account) => {
    const key = `${service}/${account}`;
    return {
      async setPassword(raw) { records.set(key, raw); },
      async getPassword() { return records.get(key) ?? null; },
      async deleteCredential() { return records.delete(key); },
    };
  });
  const other = { home: '/mock/other' };
  const ref = randomUUID(), next = randomUUID();
  assert.equal(await vault.get(db, ref), null);
  await vault.put(db, ref, { ...value, extra: true });
  assert.deepEqual(await vault.get({ ...db }, ref), value);
  const [key] = records.keys();
  for (const field of [db.home, ref, value.username, value.password]) assert.ok(!key.includes(field));
  await vault.put(other, ref, value);
  await vault.put(db, next, value);
  const updated = { ...value, password: '更新' };
  await vault.put(db, ref, updated);
  assert.deepEqual(await vault.get(db, ref), updated);
  await vault.drop(db, ref);
  await vault.drop(db, ref);
  assert.equal(await vault.get(db, ref), null);
  assert.deepEqual(await vault.get(other, ref), value);
  assert.deepEqual(await vault.get(db, next), value);
});

test('加载、读写和删除失败时丢弃底层错误及其敏感内容', async () => {
  const fail = async () => { throw new Error(value.password); };
  const ref = randomUUID();
  for (const open of [fail, () => ({ setPassword: fail, getPassword: fail, deleteCredential: fail })]) {
    const vault = createVault(open);
    for (const action of [vault.put, vault.get, vault.drop]) {
      await assert.rejects(action(db, ref, value), error => {
        assert.equal(error.message, failure.message);
        assert.equal(error.cause, undefined);
        return true;
      });
    }
  }
});

test('损坏或缺字段的凭据报固定错误，空目录和空引用不访问后端', async () => {
  let calls = 0;
  for (const raw of [value.password, 'null', '{}', '{"username":"a","password":1}']) {
    const vault = createVault(() => ({ getPassword: async () => raw }));
    await assert.rejects(vault.get(db, randomUUID()), failure);
  }
  const vault = createVault(() => { calls++; });
  await assert.rejects(vault.put({}, randomUUID(), value), failure);
  await assert.rejects(vault.drop(db, ''), failure);
  assert.equal(calls, 0);
});
