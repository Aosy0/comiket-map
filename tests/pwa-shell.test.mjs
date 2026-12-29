import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const index = readFileSync(new URL('../app/index.html', import.meta.url), 'utf8');
const sw = readFileSync(new URL('../app/sw.js', import.meta.url), 'utf8');
const map = readFileSync(new URL('../app/js/map.js', import.meta.url), 'utf8');

// 起動時にPDF.jsを同期読み込みしない
assert.equal(/<script[^>]+src="\.\/vendor\/pdf\.min\.js/.test(index), false);
assert.equal(/<script[^>]+src="\.\/js\/pdf-handler\.js/.test(index), false);
assert.match(map, /await loadScript\('\.\/vendor\/pdf\.min\.js\?v=__BUILD_ID__'\)/);

// SWのインストール時にPDFとAI用指示文を先読みしない
const assetsStart = sw.indexOf('const ASSETS_TO_CACHE');
const assetsBlock = sw.slice(assetsStart, sw.indexOf('];', assetsStart));
assert.equal(/pdf|system_instruction/.test(assetsBlock), false);
for (const asset of ['/maps/map_overview.svg', '/maps/map_east123.svg', '/js/map.js']) {
	assert.ok(assetsBlock.includes(asset), asset);
}

// 初期DOMの空srcで現在ページを再取得しない
assert.equal(index.includes('src=""'), false);
