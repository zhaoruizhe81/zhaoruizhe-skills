import { createHash } from 'node:crypto';

async function systemEntry(service, account) {
  const { AsyncEntry } = await import('@napi-rs/keyring');
  return new AsyncEntry(service, account, { linux: { store: 'secret-service' } });
}

function required(value) {
  if (typeof value !== 'string' || !value.length) throw new Error('凭据字段无效');
  return value;
}

function credentials({ username, password }) {
  return { username: required(username), password: required(password) };
}

export function createVault(openEntry) {
  async function access(db, ref, operation) {
    try {
      const key = JSON.stringify([required(db.home), required(ref)]);
      const account = createHash('sha256').update(key).digest('hex');
      const entry = await openEntry('xxt-automation', account);
      return await operation(entry);
    } catch {
      // 原生错误和 JSON 解析错误可能包含凭据内容。
      throw new Error('系统钥匙串操作失败');
    }
  }

  return {
    async put(db, ref, value) {
      await access(db, ref, entry => entry.setPassword(JSON.stringify(credentials(value))));
    },
    async get(db, ref) {
      return access(db, ref, async entry => {
        const raw = await entry.getPassword();
        return raw === null ? null : credentials(JSON.parse(raw));
      });
    },
    async drop(db, ref) {
      await access(db, ref, entry => entry.deleteCredential());
    },
  };
}

export const { put, get, drop } = createVault(systemEntry);
