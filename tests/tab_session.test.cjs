const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const source = readFileSync(join(__dirname, '../bloomcart/frontend/tab_session.py'), 'utf8');
const code = source.match(/TAB_BOOTSTRAP = r"""([\s\S]*?)"""/)[1];

function tab(initial, navigationType = 'navigate') {
  const storage = new Map(Object.entries(initial));
  const context = vm.createContext({window: {performance: {getEntriesByType() {return [{type:navigationType}];}},
    sessionStorage: {removeItem(key) {storage.delete(key);}}}});
  return {storage, run: () => vm.runInContext(code, context)};
}

test('a fresh tab discards an inherited routing ID before hydration', () => {
  const page = tab({token:'opener-routing-id', preference:'kept'});
  page.run();
  assert.equal(page.storage.has('token'), false);
  assert.equal(page.storage.get('preference'), 'kept');
});

test('SPA navigation does not reset the current document routing ID', () => {
  const page = tab({token:'old-routing-id'});
  page.run();
  page.storage.set('token', 'current-tab-routing-id');
  page.run();
  assert.equal(page.storage.get('token'), 'current-tab-routing-id');
});

test('initializing a cloned tab does not clear the original tab', () => {
  const original = tab({});
  original.run();
  original.storage.set('token','original-routing-id');
  const clone = tab({token:'original-routing-id'});
  clone.run();
  assert.equal(clone.storage.has('token'), false);
  assert.equal(original.storage.get('token'),'original-routing-id');
});

test('refresh preserves the current tab routing ID and other preferences', () => {
  const page = tab({token:'current-tab-routing-id',preference:'kept'}, 'reload');
  page.run();
  assert.equal(page.storage.get('token'), 'current-tab-routing-id');
  assert.equal(page.storage.get('preference'), 'kept');
});

test('a new tab never inherits login merely by opening a protected link', () => {
  for (const type of ['navigate','back_forward']) {
    const page = tab({token:'opener-routing-id'},type);
    page.run();
    assert.equal(page.storage.has('token'), false);
  }
});
