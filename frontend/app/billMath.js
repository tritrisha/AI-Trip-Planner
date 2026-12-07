const MAX_PAISE = 1_000_000_000;

export function parsePaise(input) {
  if (!/^\d{1,8}(?:\.\d{1,2})?$/.test(input)) return null;
  const [rupees, fraction = ''] = input.split('.');
  const amount = Number(rupees) * 100 + Number(fraction.padEnd(2, '0'));
  return amount > 0 && amount <= MAX_PAISE ? amount : null;
}

export function settlements(expenses) {
  const balances = new Map();
  const add = (id, amount) => balances.set(id, (balances.get(id) || 0) + amount);

  for (const { amount_paise: amount, payer_id: payer, participant_ids: people } of expenses) {
    if (!people.length) continue;
    add(payer, amount);
    const share = Math.floor(amount / people.length);
    const remainder = amount % people.length;
    people.forEach((id, index) => add(id, -share - (index < remainder ? 1 : 0)));
  }

  const position = sign => [...balances]
    .filter(([, amount]) => amount * sign > 0)
    .map(([id, amount]) => ({ id, amount: amount * sign }))
    .sort((first, second) => second.amount - first.amount || first.id.localeCompare(second.id));
  const debtors = position(-1);
  const creditors = position(1);
  const payments = [];
  let debtor = 0;
  let creditor = 0;

  while (debtor < debtors.length && creditor < creditors.length) {
    const from = debtors[debtor];
    const to = creditors[creditor];
    const amount = Math.min(from.amount, to.amount);
    payments.push({ from: from.id, to: to.id, amount });
    from.amount -= amount;
    to.amount -= amount;
    if (from.amount === 0) debtor += 1;
    if (to.amount === 0) creditor += 1;
  }
  return payments;
}
