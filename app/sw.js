/**
 * Service Worker - オフラインキャッシュ
 */

const CACHE_NAME = 'circlemap-v77-__BUILD_ID__';
const ASSETS_TO_CACHE = [
	'/',
	'/index.html',
	'/css/style.css?v=__BUILD_ID__',
	'/js/app.js?v=__BUILD_ID__',
	'/js/storage.js?v=__BUILD_ID__',
	'/js/map.js?v=__BUILD_ID__',
	'/js/pdf-handler.js?v=__BUILD_ID__',
	'/js/toast-info.js?v=__BUILD_ID__',
	'/vendor/pdf.min.js?v=__BUILD_ID__',
	'/vendor/pdf.worker.min.js?v=__BUILD_ID__',
	'/system_instruction.txt?v=__BUILD_ID__',
	'/manifest.json?v=__BUILD_ID__',
	'/icons/icon-180.png?v=__BUILD_ID__',
	'/icons/icon-192.png?v=__BUILD_ID__',
	'/icons/icon-512.png?v=__BUILD_ID__',
	'/maps/map_overview.svg?v=__BUILD_ID__',
	'/maps/map_east123.svg?v=__BUILD_ID__',
	'/maps/map_east7.svg?v=__BUILD_ID__',
	'/maps/map_west12.svg?v=__BUILD_ID__',
	'/maps/map_south12.svg?v=__BUILD_ID__',
];

// インストール時にアセットをキャッシュ
self.addEventListener('install', (event) => {
	console.log('[SW] Install');
	event.waitUntil(
		caches
			.open(CACHE_NAME)
			.then((cache) => {
				console.log('[SW] Caching assets');
				return cache.addAll(ASSETS_TO_CACHE);
			})
			.then(() => self.skipWaiting()),
	);
});

// 古いキャッシュを削除
self.addEventListener('activate', (event) => {
	console.log('[SW] Activate');
	event.waitUntil(
		caches
			.keys()
			.then((cacheNames) => {
				return Promise.all(cacheNames.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name)));
			})
			.then(() => self.clients.claim()),
	);
});

// ビルドID付きURLは同一ビルド内で内容が変わらないため、キャッシュ優先で扱う。
// - キャッシュがあればネットワークに触れず即座に返す（省電力・弱電波対策）
// - キャッシュが無い場合のみネットワークから取得し、成功時はキャッシュへ保存
// - キャッシュミス時はタイムアウトで打ち切らず取得完了を待つ
self.addEventListener('fetch', (event) => {
	// キャッシュ対象外のリクエスト（GET以外）は素通し
	if (event.request.method !== 'GET') {
		return;
	}

	event.respondWith(
		caches.match(event.request).then((cachedResponse) => {
			if (cachedResponse) {
				return cachedResponse;
			}
			return fetch(event.request)
				.then((response) => {
					if (response && response.status === 200 && response.type === 'basic') {
						const responseToCache = response.clone();
						return caches
							.open(CACHE_NAME)
							.then((cache) => cache.put(event.request, responseToCache))
							.then(() => response);
					}
					return response;
				})
				.catch(() => {
					// ネットワーク失敗時: ナビゲーションなら index.html へフォールバック
					if (event.request.mode === 'navigate') {
						return caches
							.match('/index.html')
							.then((fallback) => fallback || new Response('', { status: 504, statusText: 'Offline' }));
					}
					return new Response('', { status: 504, statusText: 'Offline' });
				});
		}),
	);
});
