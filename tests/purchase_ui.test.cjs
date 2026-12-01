const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Exercise the actual browser reducer without a browser or a network connection.
const source = fs.readFileSync(path.join(__dirname, '../bloomcart/frontend/purchase_ui.py'), 'utf8');
const code = source.slice(source.indexOf('const bloomPurchaseInitial ='), source.indexOf('function BloomPurchaseFlow'));
const context = vm.createContext({});
vm.runInContext(code + '\nglobalThis.initial = bloomPurchaseInitial; globalThis.reduce = bloomPurchaseReducer;', context);
const reduce = context.reduce;
const open = (epoch = 1) => reduce(context.initial, {type: 'OPEN', epoch, revision: 0});

test('Buy now changes the visible step immediately without a cart or server response', () => {
  const state = reduce(open(), {type: 'BUY', epoch: 1, revision: 0});
  assert.equal(state.visible, true);
  assert.equal(state.stage, 'review');
  assert.equal(state.pending, true);
});

test('Close always dismisses a pending checkout and late results cannot reopen it', () => {
  let state = reduce(open(), {type: 'BUY', epoch: 1, revision: 0});
  state = reduce(state, {type: 'CLOSE'});
  assert.equal(state.visible, false);
  assert.equal(state.pending, false);
  state = reduce(state, {type: 'READY', epoch: 1, revision: 1});
  state = reduce(state, {type: 'PAID', epoch: 1});
  assert.equal(state.visible, false);
});

test('An old response cannot replace a newly opened purchase', () => {
  let state = reduce(open(2), {type: 'BUY', epoch: 2, revision: 0});
  state = reduce(state, {type: 'CLOSE'});
  state = reduce(state, {type: 'OPEN', epoch: 3, revision: 0});
  state = reduce(state, {type: 'READY', epoch: 2, revision: 1});
  state = reduce(state, {type: 'PAID', epoch: 2});
  assert.equal(state.stage, 'customize');
  assert.equal(state.visible, true);
});

test('The server response opens payment, and success opens the receipt in place', () => {
  let state = reduce(open(), {type: 'BUY', epoch: 1, revision: 0});
  state = reduce(state, {type: 'READY', epoch: 1, revision: 1});
  assert.equal(state.pending, false);
  assert.equal(state.stage, 'review');
  state = reduce(state, {type: 'PAID', epoch: 1});
  assert.equal(state.stage, 'receipt');
  assert.equal(state.visible, true);
});

test('An unresponsive request has a visible retry state and permits going back', () => {
  let state = reduce(open(), {type: 'BUY', epoch: 1, revision: 0});
  state = reduce(state, {type: 'FAIL', epoch: 1, message: 'Checkout did not respond.'});
  assert.equal(state.error, 'Checkout did not respond.');
  state = reduce(state, {type: 'BUY', epoch: 1, revision: 0});
  assert.equal(state.pending, true);
  assert.equal(state.error, '');
  state = reduce(state, {type: 'BACK', epoch: 1});
  assert.equal(state.stage, 'customize');
  assert.equal(state.visible, true);
});
