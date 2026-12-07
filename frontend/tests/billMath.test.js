import assert from 'node:assert/strict';
import test from 'node:test';
import { parsePaise, settlements } from '../app/billMath.js';

test('amounts preserve decimal paise and reject invalid inputs', () => {
  assert.equal(parsePaise('999.99'), 99999);
  assert.equal(parsePaise('12.1'), 1210);
  for (const amount of ['0', '-1', '1.001', '1e3', '10000000.01']) {
    assert.equal(parsePaise(amount), null);
  }
});

test('equal splits allocate leftover paise and balance exactly', () => {
  const result = settlements([{ amount_paise: 10000, payer_id: 'a', participant_ids: ['a', 'b', 'c'] }]);
  assert.deepEqual(result, [{ from: 'b', to: 'a', amount: 3333 }, { from: 'c', to: 'a', amount: 3333 }]);
});

test('multiple expenses net out and allow a payer outside the split', () => {
  const expenses = [
    { amount_paise: 120000, payer_id: 'a', participant_ids: ['a', 'b'] },
    { amount_paise: 20000, payer_id: 'b', participant_ids: ['a'] },
  ];
  assert.deepEqual(settlements(expenses), [{ from: 'b', to: 'a', amount: 40000 }]);
  expenses.push({ amount_paise: 40000, payer_id: 'b', participant_ids: ['a'] });
  assert.deepEqual(settlements(expenses), []);
});
