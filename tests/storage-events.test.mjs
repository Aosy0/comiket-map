import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../app/js/storage.js', import.meta.url), 'utf8');

function loadStorage(storedEvents) {
	const data = new Map();
	if (storedEvents !== undefined) data.set('app_events', storedEvents);
	const context = {
		localStorage: {
			getItem: (key) => data.get(key) ?? null,
			setItem: (key, value) => data.set(key, String(value)),
			removeItem: (key) => data.delete(key),
		},
		console,
	};
	vm.runInNewContext(`${source}\nthis.Storage = Storage;`, context);
	return context.Storage;
}

const events = (stored) => Array.from(loadStorage(stored).getEvents());

assert.deepEqual(events(), ['109', '108', '107']);
assert.deepEqual(events('["107","108"]'), ['109', '108', '107']);
assert.deepEqual(events('["107","109","108"]'), ['109', '108', '107']);
assert.deepEqual(events('["107","110"]'), ['109', '107']);

const storage = loadStorage();
assert.equal(storage.getTheme(), 'auto');
assert.equal(storage.saveTheme('dark'), true);
assert.equal(storage.getTheme(), 'dark');
assert.equal(storage.saveTheme('sepia'), false);
assert.equal(storage.getTheme(), 'dark');
storage.clearAll();
assert.equal(storage.getTheme(), 'dark');

const shop = loadStorage();
const added = shop.addCircle({
	name: '紅魔館',
	space: '東1-3-ユ-27',
	day: '1',
	genre: '創作',
	memo: '',
	priority: 'high',
	purchases: [
		{ name: ' 新刊 ', price: '800.9' },
		{ name: '', price: 0 },
		{ name: '図録', price: -5 },
	],
});
assert.deepEqual(JSON.parse(JSON.stringify(added.purchases)), [
	{ name: '新刊', price: 800 },
	{ name: '図録', price: 0 },
]);
assert.equal(shop.getPurchaseTotal(added), 800);
shop.updateCircle(added.id, {
	purchases: [
		{ name: '新刊', price: 1000 },
		{ name: 'クリアファイル', price: 500 },
	],
});
assert.equal(shop.getPurchaseTotal(shop.getCircles()[0]), 1500);
shop.updateCircle(added.id, { name: '紅魔館2' });
assert.equal(shop.getPurchaseTotal(shop.getCircles()[0]), 1500);
const circles = shop.getCircles();
circles.push({
	id: 'second',
	name: 'ボドゲ会',
	space: '西1-2-ふ-27',
	day: '3',
	priority: 'medium',
	purchases: [{ name: 'チケット', price: 1200 }],
});
shop.saveCircles(circles);
assert.deepEqual(JSON.parse(JSON.stringify(shop.getDayPurchaseSummary())), {
	itemCount: 3,
	totals: { 1: 1500, 2: 0, 3: 1200 },
});
const beforeDelete = shop.getCircles();
const deletedIndex = beforeDelete.findIndex((c) => c.id === added.id);
shop.deleteCircle(added.id);
assert.equal(
	shop.getCircles().some((c) => c.id === added.id),
	false,
);
shop.restoreCircle(beforeDelete[deletedIndex], deletedIndex);
assert.equal(
	shop.getCircles().findIndex((c) => c.id === added.id),
	deletedIndex,
);
console.log('storage events ok');
