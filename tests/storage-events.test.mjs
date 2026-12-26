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
console.log('storage events ok');
