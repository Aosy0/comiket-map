/**
 * サークルマップ - メインアプリケーション
 */

/** ネイティブの dialog を開く（古いブラウザは open 属性で代替） */
function openDialog(modalOrId) {
	const dialog = typeof modalOrId === 'string' ? document.getElementById(modalOrId) : modalOrId;
	if (!dialog || dialog.open) return;
	if (typeof dialog.showModal === 'function') dialog.showModal();
	else dialog.setAttribute('open', '');
}

/** ネイティブの dialog を閉じる */
function closeDialog(modalOrId) {
	const dialog = typeof modalOrId === 'string' ? document.getElementById(modalOrId) : modalOrId;
	if (!dialog || !dialog.open) return;
	if (typeof dialog.close === 'function') dialog.close();
	else dialog.removeAttribute('open');
}

const SPACE_DRUM_ROW_HEIGHT = 44;
const SPACE_HALLS = [
	{ area: 'east123', hall: '東1', label: '東1' },
	{ area: 'east123', hall: '東2', label: '東2' },
	{ area: 'east123', hall: '東3', label: '東3' },
	{ area: 'east7', hall: '東7', label: '東7' },
	{ area: 'west12', hall: '西1', label: '西1' },
	{ area: 'west12', hall: '西2', label: '西2' },
	{ area: 'south12', hall: '南1', label: '南1' },
	{ area: 'south12', hall: '南2', label: '南2' },
	{ area: 'east123', hall: '外周', label: '東外周', ariaLabel: '外周（東1-3）' },
	{ area: 'south12', hall: '外周', label: '南外周', ariaLabel: '外周（南1-2）' },
];

const App = {
	currentDay: 'all',
	searchTerm: '',
	compactMode: false,
	themePreference: 'auto',

	// ドラッグ並び替え用
	isDraggingReorder: false,
	dragPointerId: null,
	dragCard: null,
	dragPlaceholder: null,
	dragOffsetY: 0,

	// スワイプ削除用
	swipeState: null,
	suppressClickUntil: 0,

	// スペース番号ピッカー用
	spacePickerState: null,
	spaceLoadToken: 0,
	spaceDataCache: {},

	/**
	 * 初期化
	 */
	init() {
		console.log('サークルマップ - 初期化開始');

		// スクロール位置の自動復元を無効化（リストタブは内部スクロールのため、復元でカードが隠れるのを防ぐ）
		if ('scrollRestoration' in history) {
			history.scrollRestoration = 'manual';
		}

		// 旧データ（C108固定キー）をC107へ移行（初回起動時のみ・circle読み込みより前）
		const migrated = Storage.migrateLegacyData();
		if (migrated) {
			// 既存ユーザーは移行先のC107を表示
			Storage.setCurrentEvent(Storage.LEGACY_EVENT_ID);
			// IndexedDBのマップデータ移行は非同期で実行
			Storage.migrateLegacyMapsAsync();
		}

		// 開催回セレクターを初期化
		this.initEventSelect();

		// 設定を読み込み
		this.loadSettings();

		// テーマを適用（グローバル設定）
		this.initTheme();

		this.bindEvents();
		this.initPurchaseForms();
		this.renderCircleList();
		this.updateOnlineStatus();
		this.registerServiceWorker();
		this.initInstallPrompt();
		this.checkCacheStatus();

		console.log('サークルマップ - 初期化完了');
	},

	/**
	 * 設定を読み込み
	 */
	loadSettings() {
		const settings = Storage.getSettings();
		this.compactMode = settings.compactMode || false;
	},

	/**
	 * テーマを初期化（自動・ライト・ダーク）
	 */
	initTheme() {
		this.themePreference = typeof Storage.getTheme === 'function' ? Storage.getTheme() : 'auto';

		document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
			btn.addEventListener('click', () => {
				this.themePreference = btn.dataset.themeChoice;
				if (typeof Storage.saveTheme === 'function') Storage.saveTheme(this.themePreference);
				this.applyTheme();
			});
		});

		this.themeMediaQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
		if (this.themeMediaQuery) {
			const onChange = () => {
				if (this.themePreference === 'auto') this.applyTheme();
			};
			if (typeof this.themeMediaQuery.addEventListener === 'function') {
				this.themeMediaQuery.addEventListener('change', onChange);
			} else if (typeof this.themeMediaQuery.addListener === 'function') {
				this.themeMediaQuery.addListener(onChange);
			}
		}

		this.applyTheme();
	},

	/**
	 * テーマをDOMへ適用
	 */
	applyTheme() {
		const dark =
			this.themePreference === 'dark' ||
			(this.themePreference !== 'light' && this.themeMediaQuery && this.themeMediaQuery.matches);
		document.documentElement.dataset.theme = dark ? 'dark' : 'light';
		const meta = document.getElementById('themeColorMeta');
		if (meta) meta.setAttribute('content', dark ? '#191919' : '#f6f5f4');

		const hints = {
			auto: '端末の明暗に合わせて自動で切り替えます',
			light: 'ライトテーマで表示します',
			dark: 'ダークテーマで表示します',
		};
		document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
			const selected = btn.dataset.themeChoice === this.themePreference;
			btn.classList.toggle('is-selected', selected);
			btn.setAttribute('aria-pressed', String(selected));
		});
		const hint = document.getElementById('themeHint');
		if (hint) hint.textContent = hints[this.themePreference] || hints.auto;
	},

	/**
	 * コンパクトモードを切り替え
	 */
	toggleCompactMode(enabled) {
		this.compactMode = enabled;
		Storage.saveSettings({ compactMode: enabled });
		this.renderCircleList();
	},

	/**
	 * コンパクトモード切り替えボタンの見た目を更新
	 */
	updateCompactToggleButton() {
		const btn = document.getElementById('compactToggleBtn');
		if (!btn) return;
		btn.classList.toggle('active', this.compactMode);
		btn.setAttribute('aria-pressed', String(this.compactMode));
		const label = this.compactMode ? '通常表示に切り替え' : 'コンパクト表示に切り替え';
		btn.setAttribute('aria-label', label);
		btn.title = label;
	},

	/**
	 * Service Worker登録
	 * 開発環境（localhost / 127.0.0.1）ではキャッシュ問題を避けるため登録しない。
	 */
	registerServiceWorker() {
		if ('serviceWorker' in navigator) {
			const isDev =
				location.hostname === 'localhost' || location.hostname === '127.0.0.1';
			if (isDev) {
				console.log('[SW] 開発環境のためService Workerをスキップ');
				return;
			}
			navigator.serviceWorker
				.register('/sw.js?v=__BUILD_ID__')
				.then((reg) => {
					console.log('Service Worker registered:', reg.scope);
				})
				.catch((err) => {
					console.error('Service Worker registration failed:', err);
				});
		}
	},

	// ホーム画面への追加（インストール）プロンプト
	_installPrompt: null,

	initInstallPrompt() {
		const section = document.getElementById('installSection');
		const btn = document.getElementById('installPwaBtn');
		const standalone =
			window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;

		if (standalone) {
			section?.classList.add('hidden');
			return;
		}

		window.addEventListener('beforeinstallprompt', (e) => {
			e.preventDefault();
			this._installPrompt = e;
		});

		window.addEventListener('appinstalled', () => {
			this._installPrompt = null;
			this.showToast('ホーム画面に追加しました', 0);
		});

		btn?.addEventListener('click', async () => {
			if (!this._installPrompt) {
				const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
				this.showToast(
					isIOS
						? '共有ボタンから「ホーム画面に追加」を選んでください'
						: 'ブラウザのメニューから「ホーム画面に追加」を選んでください',
					1,
				);
				return;
			}
			this._installPrompt.prompt();
			try {
				await this._installPrompt.userChoice;
			} catch (_) {}
			this._installPrompt = null;
		});
	},

	/**
	 * イベントバインド
	 */
	bindEvents() {
		// タブ切り替え
		document.querySelectorAll('.tab-btn').forEach((btn) => {
			btn.addEventListener('click', (e) => this.switchTab(e.target.closest('.tab-btn').dataset.tab));
		});

		// 日付フィルター
		document.querySelectorAll('.filter-btn').forEach((btn) => {
			btn.addEventListener('click', (e) => this.filterByDay(e.target.dataset.day));
		});

		// 検索
		const searchInput = document.getElementById('searchInput');
		if (searchInput) {
			searchInput.addEventListener('input', (e) => {
				this.searchTerm = e.target.value;
				clearTimeout(this.searchRenderTimer);
				this.searchRenderTimer = setTimeout(() => this.renderCircleList(), 150);
			});
		}

		// サークル追加フォーム
		const addForm = document.getElementById('addCircleForm');
		if (addForm) {
			addForm.addEventListener('submit', (e) => this.handleAddCircle(e));
		}

		// 編集フォーム
		const editForm = document.getElementById('editCircleForm');
		if (editForm) {
			editForm.addEventListener('submit', (e) => this.handleEditCircle(e));
		}

		// モーダル閉じる
		const closeModal = document.getElementById('closeModal');
		if (closeModal) {
			closeModal.addEventListener('click', () => this.closeEditModal());
		}

		// 削除ボタン
		const deleteBtn = document.getElementById('deleteCircle');
		if (deleteBtn) {
			deleteBtn.addEventListener('click', () => this.handleDeleteCircle());
		}

		// エクスポート
		const exportBtn = document.getElementById('exportData');
		if (exportBtn) {
			exportBtn.addEventListener('click', () => this.exportData());
		}

		// インポート
		const importBtn = document.getElementById('importData');
		const importFile = document.getElementById('importFile');
		if (importBtn && importFile) {
			importBtn.addEventListener('click', () => importFile.click());
			importFile.addEventListener('change', (e) => this.importData(e));
		}

		// データ削除
		const clearBtn = document.getElementById('clearData');
		if (clearBtn) {
			clearBtn.addEventListener('click', () => this.clearAllData());
		}

		// 全マップリセット
		const resetAllMapsBtn = document.getElementById('resetAllMaps');
		if (resetAllMapsBtn) {
			resetAllMapsBtn.addEventListener('click', () => this.resetAllMaps());
		}

		// アプリ強制更新
		const forceUpdateBtn = document.getElementById('forceUpdate');
		if (forceUpdateBtn) {
			forceUpdateBtn.addEventListener('click', () => this.forceUpdate());
		}

		// コンパクトモード切り替え（リスト画面のボタン）
		const compactToggleBtn = document.getElementById('compactToggleBtn');
		if (compactToggleBtn) {
			compactToggleBtn.addEventListener('click', () => this.toggleCompactMode(!this.compactMode));
		}
		this.updateCompactToggleButton();

		// オンライン状態監視
		window.addEventListener('online', () => this.updateOnlineStatus());
		window.addEventListener('offline', () => this.updateOnlineStatus());

		// モーダル外クリックで閉じる（closedby="any" 非対応ブラウザ向け）
		for (const modal of document.querySelectorAll('dialog.modal')) {
			modal.addEventListener('click', (e) => {
				if (e.target === modal) closeDialog(modal);
			});
		}

		// スペース番号選択シート
		const spacePicker = document.getElementById('spacePicker');
		if (spacePicker) {
			spacePicker.addEventListener('close', () => {
				this.spacePickerState = null;
			});
			spacePicker.addEventListener('click', (e) => {
				if (e.target === spacePicker) this.closeSpacePicker();
			});
		}
		document.querySelectorAll('[data-space-picker]').forEach((btn) => {
			btn.addEventListener('click', () => this.openSpacePicker(btn.dataset.spacePicker));
		});
		document.querySelectorAll('#spaceNumber, #editSpaceNumber').forEach((input) => {
			input.addEventListener('click', () => this.openSpacePicker(input.id));
			input.addEventListener('keydown', (e) => {
				if (e.key === 'Enter' || e.key === ' ') {
					e.preventDefault();
					this.openSpacePicker(input.id);
				}
			});
		});
		const spaceHallChips = document.getElementById('spaceHallChips');
		if (spaceHallChips) {
			spaceHallChips.addEventListener('click', (e) => {
				const chip = e.target.closest('[data-space-hall]');
				if (chip) this.selectSpaceHall(Number(chip.dataset.spaceHall));
			});
		}
		const addDrumKeys = (colId, kind) => {
			const drum = document.getElementById(colId);
			if (!drum) return;
			drum.addEventListener('click', (e) => {
				const row = e.target.closest('.drum-row');
				if (row) this.selectDrumRow(kind, Number(row.dataset.index));
			});
			drum.addEventListener('scroll', () => this.onDrumScroll(kind), { passive: true });
			drum.addEventListener('keydown', (e) => {
				if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
				const row = e.target.closest('.drum-row');
				if (!row) return;
				e.preventDefault();
				const nextIndex = Number(row.dataset.index) + (e.key === 'ArrowDown' ? 1 : -1);
				this.selectDrumRow(kind, nextIndex);
				const nextRow = drum.querySelector(`.drum-row[data-index="${nextIndex}"]`);
				if (nextRow) nextRow.focus();
			});
		};
		addDrumKeys('spaceIslandDrum', 'island');
		addDrumKeys('spaceNumberDrum', 'number');
		const spacePickerClose = document.getElementById('spacePickerClose');
		if (spacePickerClose) spacePickerClose.addEventListener('click', () => this.closeSpacePicker());
		const spacePickerCancel = document.getElementById('spacePickerCancel');
		if (spacePickerCancel) spacePickerCancel.addEventListener('click', () => this.closeSpacePicker());
		const spacePickerConfirm = document.getElementById('spacePickerConfirm');
		if (spacePickerConfirm) spacePickerConfirm.addEventListener('click', () => this.confirmSpacePicker());

		// AIチャットを開く
		const openAIChatBtn = document.getElementById('open-aichat');
		if (openAIChatBtn) {
			openAIChatBtn.addEventListener('click', () => {
				document.getElementById('aichat').classList.add('show');
				document.body.classList.add('aichat-open');
			});
		}

		// AIチャットを閉じる
		const closeAIChatBtn = document.getElementById('close-aichat');
		if (closeAIChatBtn) {
			closeAIChatBtn.addEventListener('click', () => {
				document.getElementById('aichat').classList.remove('show');
				document.body.classList.remove('aichat-open');
			});
		}

		// 吹き出しの1行あたりの文字数制限
		// 全角換算で maxWidth 文字ごとに改行を挿入する
		const wrapText = (text, maxWidth = 30) => {
			const lines = [];

			// ユーザーが自分で入力した改行はそのまま尊重する
			for (const paragraph of text.split('\n')) {
				let line = '';
				let lineWidth = 0;

				for (const char of paragraph) {
					const charWidth = /[^\x00-\xff]/.test(char) ? 2 : 1; // 全角=2、半角=1

					if (lineWidth + charWidth > maxWidth) {
						lines.push(line);
						line = char;
						lineWidth = charWidth;
					} else {
						line += char;
						lineWidth += charWidth;
					}
				}
				lines.push(line);
			}
			return lines.join('\n');
		};

		// GeminiAPIの呼び出し
		let systemInstruction = null;
		const callGeminiAPI = async (prompt) => {
			if (navigator.onLine === false) {
				return 'オフラインではAIチャットを利用できません。通信できる場所で再度お試しください。';
			}
			if (!systemInstruction) {
				systemInstruction = await fetch('/system_instruction.txt?v=__BUILD_ID__').then((res) => res.text());
			}
			try {
				const response = await fetch('/api/gemini', {
					method: 'POST',
					headers: {
						'Content-Type': 'application/json',
					},
					body: JSON.stringify({
						system_instruction: {
							parts: [{ text: systemInstruction }],
						},
						contents: [
							{
								parts: [{ text: prompt }],
							},
						],
					}),
				});
				const data = await response.json();
				console.log(data);

				if (!response.ok) {
					const status = data.error?.status;
					if (status === 'RESOURCE_EXHAUSTED') {
						return 'リクエストが多すぎます。少し待ってから再度お試しください。';
					}
					return `エラーが発生しました（${response.status}）`;
				}

				return data.candidates[0].content.parts[0].text;
			} catch (e) {
				console.error('Gemini APIエラー:', e);
				return 'エラーが発生しました';
			}
		};

		const aichatForm = document.getElementById('aichat-form');
		const promptSubmitButton = document.getElementById('aichat-submitbutton');
		if (aichatForm && promptSubmitButton) {
			promptSubmitButton.addEventListener('click', async () => {
				const prompt = aichatForm.value;
				aichatForm.value = '';
				aichatForm.disabled = true;
				const aichatBody = document.getElementById('aichat-body');

				if (aichatBody) {
					// 折り返し処理 + HTMLエスケープ（XSS対策）
					const wrappedPrompt = wrapText(prompt, 30)
						.replace(/&/g, '&amp;')
						.replace(/</g, '&lt;')
						.replace(/>/g, '&gt;')
						.replace(/\n/g, '<br>');
					const promptHTML = `
						<div class="aichat-speechbubble-user-container">
								<div class="aichat-speechbubble-user">
										${wrappedPrompt}
								</div>
						</div>`;
					aichatBody.insertAdjacentHTML('beforeend', promptHTML);

					const waitingForReplyHTML = `
					<div id='waitingForReply' class="aichat-speechbubble-ai-container">
							<div class="aichat-speechbubble-ai">
									入力中...
							</div>
					</div>`;
					aichatBody.insertAdjacentHTML('beforeend', waitingForReplyHTML);

					const reply = await callGeminiAPI(prompt);
					if (reply) {
						if (document.getElementById('waitingForReply')) {
							document.getElementById('waitingForReply').remove();
						}

						const wrappedReply = wrapText(reply, 30)
							.replace(/&/g, '&amp;')
							.replace(/</g, '&lt;')
							.replace(/>/g, '&gt;')
							.replace(/\n/g, '<br>');
						const replyHTML = `
						<div class="aichat-speechbubble-ai-container">
								<div class="aichat-speechbubble-ai">
										${wrappedReply}
								</div>
						</div>`;
						aichatBody.insertAdjacentHTML('beforeend', replyHTML);
					}

					if (document.getElementById('waitingForReply')) {
						document.getElementById('waitingForReply').remove();
					}

					aichatForm.disabled = false;
				}
			});
		}
	},

	/**
	 * タブ切り替え
	 */
	switchTab(tabId) {
		// ボタンのアクティブ状態
		document.querySelectorAll('.tab-btn').forEach((btn) => {
			btn.classList.toggle('active', btn.dataset.tab === tabId);
			if (btn.dataset.tab === tabId) btn.setAttribute('aria-current', 'page');
			else btn.removeAttribute('aria-current');
		});

		// コンテンツの表示
		document.querySelectorAll('.tab-content').forEach((content) => {
			content.classList.toggle('active', content.id === `tab-${tabId}`);
		});

		// リストタブは body スクロールが無効なため、前のタブのスクロール位置を引き継がない
		if (tabId === 'list') {
			window.scrollTo(0, 0);
		}

		// マップタブに切り替えた場合、表示後にフィット調整
		if (tabId === 'map') {
			if (typeof MapViewer !== 'undefined' && !MapViewer.initialized) {
				MapViewer.init();
			}
			// DOMの更新を待ってからフィット処理を実行
			requestAnimationFrame(() => {
				if (typeof MapViewer !== 'undefined' && MapViewer.fitToContainer) {
					MapViewer.fitToContainer();
				}
			});
		}

		// 設定タブに切り替えた場合、マップ管理リストを更新
		if (tabId === 'settings') {
			this.updateMapManagementList();
		}

		// タブ切り替え時にAIチャット画面を閉じる
		if (document.getElementById('aichat')) {
			document.getElementById('aichat').classList.remove('show');
			document.body.classList.remove('aichat-open');
		}
	},

	/**
	 * 開催回セレクターの初期化
	 */
	initEventSelect() {
		const select = document.getElementById('eventSelect');
		if (!select) return;
		this.updateEventSelectOptions();
		select.addEventListener('change', (e) => this.switchEvent(e.target.value));
	},

	/**
	 * 開催回セレクターのオプションを更新
	 */
	updateEventSelectOptions() {
		const select = document.getElementById('eventSelect');
		if (!select) return;
		const events = Storage.getEvents();
		const current = Storage.getCurrentEvent();
		select.innerHTML = '';
		for (const eventId of events) {
			const option = document.createElement('option');
			option.value = eventId;
			option.textContent = Storage.getEventLabel(eventId);
			if (eventId === current) option.selected = true;
			select.appendChild(option);
		}
	},

	/**
	 * 開催回を切り替えて各データを再読み込み
	 */
	switchEvent(eventId) {
		if (eventId === Storage.getCurrentEvent()) return;
		Storage.setCurrentEvent(eventId);

		// 設定を再読み込み
		this.loadSettings();

		// サークル一覧を再描画
		this.renderCircleList();

		// マップを再読み込み（カスタムマップはイベント別DB）
		if (typeof MapViewer !== 'undefined' && MapViewer.initialized) {
			MapViewer.loadMap(MapViewer.currentMapKey);
		}

		// 設定タブの表示を更新
		this.updateMapManagementList();

		this.showToast(`${Storage.getEventLabel(eventId)}に切り替えました`, 0);
	},

	/**
	 * 日付フィルター
	 */
	filterByDay(day) {
		this.currentDay = day;
		document.querySelectorAll('.filter-btn').forEach((btn) => {
			btn.classList.toggle('active', btn.dataset.day === day);
		});
		this.renderCircleList();
	},

	/**
	 * サークルリスト描画
	 */
	renderCircleList() {
		const container = document.getElementById('circleList');
		if (!container) return;

		// コンパクトモードのクラスを切り替え
		container.classList.toggle('compact', this.compactMode);
		this.updateCompactToggleButton();
		this.renderDaySummary();

		const circles = Storage.filterCircles({
			day: this.currentDay,
			search: this.searchTerm,
			skipSort: true,
		});

		if (circles.length === 0) {
			const message = Storage.getCircles().length > 0 ? '条件に一致するサークルはありません' : '登録されたサークルはありません';
			container.classList.add('is-empty');
			container.innerHTML = `<p class="empty-message">${message}</p>`;
			return;
		}
		container.classList.remove('is-empty');

		// コンパクトモードに応じてカード生成関数を選択
		const createCard = this.compactMode ? this.createCompactCircleCard.bind(this) : this.createCircleCard.bind(this);
		container.innerHTML = circles.map((circle) => this.createSwipeItem(circle, createCard(circle))).join('');

		// ドラッグ並び替えを有効化（コンテナに1回だけバインド）
		this.bindDragReorder(container);
		this.bindSwipeDelete(container);

		// カードのイベントバインド
		container.querySelectorAll('.circle-card').forEach((card) => {
			card.addEventListener('click', (e) => {
				if (this.isDraggingReorder) return;
				if (Date.now() < this.suppressClickUntil) return;
				if (!e.target.closest('.check-btn') && !e.target.closest('.drag-handle')) {
					this.openEditModal(card.dataset.id);
				}
			});
		});

		// チェックボタンのイベント
		container.querySelectorAll('.check-btn').forEach((btn) => {
			btn.addEventListener('click', (e) => {
				e.stopPropagation();
				this.toggleCheck(btn.dataset.id);
			});
		});
	},

	/**
	 * 日別の合計金額を描画
	 */
	renderDaySummary() {
		const summaryEl = document.getElementById('daySummary');
		if (!summaryEl) return;
		const summary = Storage.getDayPurchaseSummary();
		if (summary.itemCount === 0) {
			summaryEl.hidden = true;
			summaryEl.innerHTML = '';
			return;
		}
		summaryEl.hidden = false;
		const days = ['1', '2', '3'];
		summaryEl.innerHTML = `
			<div class="day-summary-head">
				<h2 class="day-summary-title">日別の合計金額</h2>
				<span class="day-summary-sub">買うもの ${summary.itemCount}件</span>
			</div>
			<div class="day-totals">
				${days.map((day) => {
					const active = this.currentDay === day ? ' active' : '';
					return `<div class="day-total${active}"><span class="day-label">${day}日目</span><span class="day-yen">${this.formatYen(summary.totals[day])}</span></div>`;
				}).join('')}
			</div>
		`;
	},

	/**
	 * スワイプ削除用のラッパー
	 */
	createSwipeItem(circle, cardHtml) {
		const id = this.escapeHtml(circle.id);
		return `
			<div class="swipe-item" data-id="${id}">
				<div class="swipe-stage">
					<div class="swipe-zone" aria-hidden="true">
						<span class="swipe-zone-inner">
							<svg class="icon" aria-hidden="true"><use href="#icon-delete" /></svg>
							<span>削除</span>
						</span>
					</div>
					${cardHtml}
				</div>
				<div class="swipe-hint" aria-hidden="true">
					<span class="swipe-hint-icon"><svg class="icon" aria-hidden="true"><use href="#icon-delete" /></svg></span>
					<span class="swipe-hint-body">
						<span class="swipe-hint-title">スワイプして削除</span>
						<span class="swipe-hint-sub">左へさらにスライドして指を離す</span>
					</span>
				</div>
			</div>
		`;
	},

	/**
	 * 左スワイプ削除のイベントをバインド（1回だけ）
	 */
	bindSwipeDelete(container) {
		if (!container || container.dataset.swipeBound === '1') return;
		container.dataset.swipeBound = '1';
		container.addEventListener('pointerdown', (e) => this.onSwipeStart(e));
		container.addEventListener('pointermove', (e) => this.onSwipeMove(e), { passive: false });
		const end = (e) => this.onSwipeEnd(e);
		container.addEventListener('pointerup', end);
		container.addEventListener('pointercancel', end);
	},

	onSwipeStart(e) {
		if (this.isDraggingReorder || this.swipeState) return;
		if (e.pointerType === 'mouse') return;
		if (e.isPrimary === false) return;
		if (e.target.closest('button, a, input, select, textarea, .drag-handle')) return;
		const item = e.target.closest('.swipe-item');
		if (!item) return;
		const card = item.querySelector('.circle-card');
		if (!card) return;
		this.swipeState = {
			item,
			card,
			pointerId: e.pointerId,
			startX: e.clientX,
			startY: e.clientY,
			dx: 0,
			visualX: 0,
			locked: null,
		};
	},

	onSwipeMove(e) {
		const state = this.swipeState;
		if (!state || state.pointerId !== e.pointerId) return;
		const dx = e.clientX - state.startX;
		const dy = e.clientY - state.startY;
		if (!state.locked) {
			if (Math.abs(dy) > 10 && Math.abs(dy) >= Math.abs(dx)) {
				this.swipeState = null;
				return;
			}
			if (dx < -10 && Math.abs(dx) > Math.abs(dy)) {
				state.locked = 'horizontal';
				state.item.classList.add('swiping');
				state.card.style.transition = 'none';
				try {
					state.item.setPointerCapture(e.pointerId);
				} catch (_) {}
			} else {
				return;
			}
		}
		if (state.locked !== 'horizontal') return;
		if (e.cancelable) e.preventDefault();
		state.dx = dx;
		const max = state.item.offsetWidth || 360;
		state.visualX = this.swipeVisualOffset(dx, max);
		state.card.style.transform = `translateX(${state.visualX}px)`;
	},

	/**
	 * スワイプ距離が増えるほど抵抗を強める（iOS風のラバーバンド）
	 */
	swipeVisualOffset(dx, width) {
		const threshold = Math.max(96, width * 0.3);
		const distance = Math.min(width, Math.max(0, -dx));
		const start = threshold * 0.65;
		if (distance <= start) return -distance;
		const range = threshold * 0.7;
		const extra = distance - start;
		return -(start + extra / (1 + extra / range));
	},

	onSwipeEnd(e) {
		const state = this.swipeState;
		if (!state || state.pointerId !== e.pointerId) return;
		if (state.locked === 'horizontal') {
			const width = state.item.offsetWidth || 360;
			const threshold = Math.max(96, width * 0.3);
			if (state.visualX <= -threshold) {
				const id = state.card.dataset.id || state.item.dataset.id;
				this.swipeState = null;
				this.suppressClickUntil = Date.now() + 400;
				try {
					state.item.releasePointerCapture(e.pointerId);
				} catch (_) {}
				this.deleteCircleWithUndo(id);
				return;
			}
			state.card.style.transition = '';
			state.card.style.transform = '';
			state.item.classList.remove('swiping');
			if (e.pointerType !== 'mouse' && e.type === 'pointerup') {
				this.suppressClickUntil = Date.now() + 250;
			}
		}
		this.swipeState = null;
	},

	/**
	 * 即削除して元に戻すトーストを表示
	 */
	deleteCircleWithUndo(id) {
		const circles = Storage.getCircles();
		const index = circles.findIndex((c) => c.id === id);
		if (index === -1) return;
		const deleted = circles[index];
		const remaining = Storage.deleteCircle(id);
		if (remaining.some((c) => c.id === id)) return;
		this.renderCircleList();
		this.showToast(`${deleted.name}を削除しました`, 0, {
			actionLabel: '元に戻す',
			duration: 5000,
			onAction: () => {
				Storage.restoreCircle(deleted, index);
				this.renderCircleList();
				this.showToast('元に戻しました', 0);
			},
		});
	},

	/**
	 * エリア判定（スペース先頭の東西南北）
	 */
	getAreaFromSpace(space) {
		const head = String(space || "").trim().charAt(0);
		if (head === "東") return "east";
		if (head === "西") return "west";
		if (head === "南") return "south";
		return "other";
	},

	/**
	 * 優先度の正規化
	 */
	getPriorityValue(priority) {
		return priority === "high" || priority === "medium" || priority === "low" ? priority : "medium";
	},

	/**
	 * 優先度インジケーター（3本バー＋文字）
	 */
	renderPriorityIndicator(priority, withSrLabel = false) {
		const value = this.getPriorityValue(priority);
		const labels = { high: "高", medium: "中", low: "低" };
		const srLabel = withSrLabel ? '<span class="sr-only">優先度 </span>' : "";
		return `<span class="priority-indicator">${srLabel}<span class="priority-bars" aria-hidden="true"><span></span><span></span><span></span></span><span class="priority-label">${labels[value]}</span></span>`;
	},

	/**
	 * チェックボタン
	 */
	renderCheckButton(circle) {
		const checked = Boolean(circle.checked);
		const label = `${this.escapeHtml(circle.name)}を${checked ? "未チェックに戻す" : "チェック済みにする"}`;
		return `<button type="button" class="check-btn" data-id="${this.escapeHtml(circle.id)}" aria-pressed="${checked}" aria-label="${label}"><span class="check-box" aria-hidden="true"></span></button>`;
	},

	/**
	 * ドラッグハンドル
	 */
	renderDragHandle() {
		return '<button type="button" class="drag-handle" aria-label="ドラッグして並び替え" title="ドラッグして並び替え"><span class="drag-dots" aria-hidden="true"></span></button>';
	},

	/**
	 * サークルカードHTML生成
	 */
	createCircleCard(circle) {
		const checked = Boolean(circle.checked);
		const priority = this.getPriorityValue(circle.priority);
		const area = this.getAreaFromSpace(circle.space);
		const genreRow = circle.genre
			? `<div class="circle-prop"><dt>ジャンル</dt><dd>${this.escapeHtml(circle.genre)}</dd></div>`
			: "";
		const memo = circle.memo
			? `<div class="circle-memo"><span class="circle-memo-label">メモ</span><p class="circle-memo-text">${this.escapeHtml(circle.memo)}</p></div>`
			: "";
		const purchases = Storage.normalizePurchases(circle.purchases);
		const purchase = purchases.length
			? `
				<div class="circle-purchase">
					<div class="circle-purchase-head">
						<span class="circle-purchase-title">買うもの・合計</span>
						<span class="circle-purchase-total">${this.formatYen(Storage.getPurchaseTotal(circle))}</span>
					</div>
					${purchases.map((item) => `
						<div class="circle-purchase-row">
							<span class="circle-purchase-name">${this.escapeHtml(item.name || '（品名なし）')}</span>
							<span class="circle-purchase-price">${this.formatYen(item.price)}</span>
						</div>
					`).join('')}
				</div>
			`
			: "";

		return `
            <div class="circle-card${checked ? " checked" : ""}" data-id="${this.escapeHtml(circle.id)}" data-area="${area}" data-priority="${priority}">
                <div class="circle-card-top">
                    <span class="circle-space">${this.escapeHtml(circle.space)}</span>
                    ${this.renderDragHandle()}
                </div>
                <div class="circle-titlerow">
                    ${this.renderCheckButton(circle)}
                    <div class="circle-name">${this.escapeHtml(circle.name)}</div>
                </div>
                <dl class="circle-props">
                    <div class="circle-prop"><dt>日程</dt><dd>${this.escapeHtml(circle.day)}日目</dd></div>
                    ${genreRow}
                    <div class="circle-prop"><dt>優先度</dt><dd>${this.renderPriorityIndicator(priority)}</dd></div>
                </dl>
               ${memo}
               ${purchase}
           </div>
       `;
	},

	/**
	 * コンパクトモード用サークルカードHTML生成
	 */
	createCompactCircleCard(circle) {
		const checked = Boolean(circle.checked);
		const priority = this.getPriorityValue(circle.priority);
		const area = this.getAreaFromSpace(circle.space);

		return `
            <div class="circle-card${checked ? " checked" : ""}" data-id="${this.escapeHtml(circle.id)}" data-area="${area}" data-priority="${priority}">
                ${this.renderCheckButton(circle)}
                <span class="circle-space">${this.escapeHtml(circle.space)}</span>
                <span class="circle-name">${this.escapeHtml(circle.name)}</span>
                <span class="circle-day">${this.escapeHtml(circle.day)}日目</span>
                ${this.renderPriorityIndicator(priority, true)}
                ${this.renderDragHandle()}
            </div>
        `;
	},

	/**
	 * ドラッグ並び替えのイベントをバインド（1回だけ）
	 */
	bindDragReorder(container) {
		if (!container || container.dataset.dragBound === '1') return;
		container.dataset.dragBound = '1';

		container.addEventListener('pointerdown', (e) => {
			const handle = e.target.closest('.drag-handle');
			if (!handle) return;
			const item = handle.closest('.swipe-item');
			if (!item) return;
			if (this.swipeState) return;

			// 右クリック等は無視
			if (e.button != null && e.button !== 0) return;

			this.startDragReorder(e, container, item, handle);
		});

		container.addEventListener(
			'pointermove',
			(e) => {
				if (!this.isDraggingReorder) return;
				if (this.dragPointerId !== e.pointerId) return;
				this.onDragReorderMove(e, container);
			},
			{ passive: false },
		);

		const end = (e) => {
			if (!this.isDraggingReorder) return;
			if (this.dragPointerId !== e.pointerId) return;
			this.endDragReorder(container);
		};

		container.addEventListener('pointerup', end);
		container.addEventListener('pointercancel', end);
	},

	startDragReorder(e, container, item, handle) {
		e.preventDefault();

		this.isDraggingReorder = true;
		this.dragPointerId = e.pointerId;
		this.dragCard = item;

		const rect = item.getBoundingClientRect();
		this.dragOffsetY = e.clientY - rect.top;

		// プレースホルダーを挿入（カード分のスペースを確保）
		const placeholder = document.createElement('div');
		placeholder.className = 'circle-placeholder';
		placeholder.style.height = `${rect.height}px`;
		this.dragPlaceholder = placeholder;

		container.insertBefore(placeholder, item);

		// カードを浮かせる
		const innerCard = item.querySelector('.circle-card');
		if (innerCard) innerCard.classList.add('dragging');
		item.classList.add('is-dragging');
		item.style.position = 'fixed';
		item.style.left = `${rect.left}px`;
		item.style.top = `${rect.top}px`;
		item.style.width = `${rect.width}px`;
		item.style.zIndex = '1000';
		item.style.pointerEvents = 'none';

		// ポインタキャプチャ（取りこぼし防止）
		if (handle.setPointerCapture) {
			try {
				handle.setPointerCapture(e.pointerId);
			} catch (_) {}
		}
	},

	onDragReorderMove(e, container) {
		e.preventDefault();
		if (!this.dragCard || !this.dragPlaceholder) return;

		// ドラッグ中カードの見た目位置
		this.dragCard.style.top = `${e.clientY - this.dragOffsetY}px`;

		const el = document.elementFromPoint(e.clientX, e.clientY);
		const overCard = el?.closest?.('.circle-card');
		const overItem = overCard?.closest?.('.swipe-item');
		if (!overItem) return;
		if (overItem === this.dragCard) return;
		if (overItem.classList.contains('is-dragging')) return;

		const overRect = overItem.getBoundingClientRect();
		const before = e.clientY < overRect.top + overRect.height / 2;

		if (before) {
			container.insertBefore(this.dragPlaceholder, overItem);
		} else {
			container.insertBefore(this.dragPlaceholder, overItem.nextSibling);
		}
	},

	endDragReorder(container) {
		if (!this.dragCard || !this.dragPlaceholder) {
			this.isDraggingReorder = false;
			this.dragPointerId = null;
			return;
		}

		// DOMに戻す
		const innerCard = this.dragCard.querySelector('.circle-card.dragging');
		if (innerCard) innerCard.classList.remove('dragging');
		this.dragCard.classList.remove('is-dragging');
		this.dragCard.style.position = '';
		this.dragCard.style.left = '';
		this.dragCard.style.top = '';
		this.dragCard.style.width = '';
		this.dragCard.style.zIndex = '';
		this.dragCard.style.pointerEvents = '';

		container.insertBefore(this.dragCard, this.dragPlaceholder);
		this.dragPlaceholder.remove();

		// 表示中リストの順を保存（フィルタ/検索中でも「表示されている枠」の中だけ入れ替え）
		const visibleIds = Array.from(container.querySelectorAll('.circle-card'))
			.map((node) => node.dataset.id)
			.filter(Boolean);
		this.persistVisibleOrder(visibleIds);

		// 状態リセット
		this.isDraggingReorder = false;
		this.dragPointerId = null;
		this.dragCard = null;
		this.dragPlaceholder = null;
		this.dragOffsetY = 0;

		// 再描画（イベント/状態の整合性を保つ）
		this.renderCircleList();
	},

	/**
	 * 表示中サークルの新しい順序を、全データへ反映して保存
	 */
	persistVisibleOrder(visibleIds) {
		if (!Array.isArray(visibleIds) || visibleIds.length === 0) return;

		const all = Storage.getCircles();
		const visibleSet = new Set(visibleIds);
		const queue = visibleIds.map((id) => all.find((c) => c.id === id)).filter(Boolean);

		if (queue.length !== visibleIds.length) return;

		let i = 0;
		const reordered = all.map((c) => (visibleSet.has(c.id) ? queue[i++] : c));
		Storage.saveCircles(reordered);
	},

	/**
	 * 買うもの・金額の入力欄を初期化
	 */
	initPurchaseForms() {
		document.querySelectorAll('.buy-group').forEach((group) => {
			if (group.dataset.buyBound === '1') return;
			group.dataset.buyBound = '1';
			const rows = group.querySelector('[data-buy-rows]');
			const addBtn = group.querySelector('[data-buy-add]');
			if (addBtn) {
				addBtn.addEventListener('click', () => this.addBuyRow(group, {}, true));
			}
			if (rows) {
				rows.addEventListener('input', () => this.updateBuyGroupTotals(group));
				rows.addEventListener('click', (e) => {
					const remove = e.target.closest('.buy-remove');
					if (!remove) return;
					const row = remove.closest('.buy-edit-row');
					if (!row) return;
					if (rows.querySelectorAll('.buy-edit-row').length > 1) {
						row.remove();
					} else {
						row.querySelectorAll('input').forEach((input) => {
							input.value = '';
						});
					}
					this.updateBuyGroupTotals(group);
				});
			}
		});
		this.setBuyRows('add', []);
	},

	createBuyRow(item = {}) {
		const name = this.escapeHtml(item.name || '');
		const price = item.price ? String(item.price) : '';
		return `
			<div class="buy-edit-row">
				<input type="text" class="buy-name" placeholder="品名" aria-label="品名" value="${name}" autocomplete="off" />
				<input type="number" class="buy-price" min="0" step="1" inputmode="numeric" placeholder="0" aria-label="金額" value="${price}" />
				<button type="button" class="buy-remove" aria-label="この行を削除">×</button>
			</div>`;
	},

	addBuyRow(group, item = {}, focus = false) {
		const rows = group?.querySelector('[data-buy-rows]');
		if (!rows) return;
		rows.insertAdjacentHTML('beforeend', this.createBuyRow(item));
		if (focus) {
			const nameInput = rows.lastElementChild?.querySelector('.buy-name');
			if (nameInput) nameInput.focus();
		}
		this.updateBuyGroupTotals(group);
	},

	setBuyRows(prefix, purchases) {
		const group = document.querySelector(`.buy-group[data-buy-prefix="${prefix}"]`);
		if (!group) return;
		const rows = group.querySelector('[data-buy-rows]');
		if (!rows) return;
		const list = Storage.normalizePurchases(purchases);
		rows.innerHTML = list.length > 0 ? list.map((item) => this.createBuyRow(item)).join('') : this.createBuyRow();
		this.updateBuyGroupTotals(group);
	},

	collectBuyRows(prefix) {
		const group = document.querySelector(`.buy-group[data-buy-prefix="${prefix}"]`);
		if (!group) return [];
		return Array.from(group.querySelectorAll('.buy-edit-row'))
			.map((row) => ({
				name: row.querySelector('.buy-name')?.value.trim() || '',
				price: Math.max(0, Math.floor(Number(row.querySelector('.buy-price')?.value) || 0)),
			}))
			.filter((item) => item.name || item.price > 0);
	},

	updateBuyGroupTotals(group) {
		if (!group) return;
		const total = Array.from(group.querySelectorAll('.buy-edit-row')).reduce((sum, row) => {
			return sum + Math.max(0, Math.floor(Number(row.querySelector('.buy-price')?.value) || 0));
		}, 0);
		const totalEl = group.querySelector('[data-buy-total]');
		const headEl = group.querySelector('[data-buy-head-total]');
		if (totalEl) totalEl.textContent = this.formatYen(total);
		if (headEl) headEl.textContent = `合計 ${this.formatYen(total)}`;
	},

	/**
	 * スペース表記からマップのエリアキーを判定
	 */
	getSpaceAreaFromValue(value) {
		const v = String(value || '').trim();
		if (v.startsWith('東7')) return 'east7';
		if (v.startsWith('西1-2') || /^西[12]-/.test(v)) return 'west12';
		if (v.startsWith('南1-2') || /^南[12]-/.test(v)) return 'south12';
		if (v.startsWith('東') || v.startsWith('外周')) return 'east123';
		return 'east123';
	},

	/**
	 * マップSVGからホール・島・番号の候補を取得
	 */
	async loadSpaceArea(areaKey) {
		if (this.spaceDataCache[areaKey]) return this.spaceDataCache[areaKey];
		if (typeof MapViewer === 'undefined' || typeof MapViewer.fetchSvgText !== 'function') {
			throw new Error('MapViewer is not ready');
		}
		const src = MapViewer.mapUrl(areaKey);
		if (!src) throw new Error('Unknown map area');
		const svgText = await MapViewer.fetchSvgText(areaKey, src);
		const doc = new DOMParser().parseFromString(svgText, 'image/svg+xml');
		const halls = [];
		const hallIndex = new Map();
		doc.querySelectorAll('[data-circle]').forEach((cell) => {
			const hallName = cell.getAttribute('data-hall') || '';
			const islandName = cell.getAttribute('data-island') || '';
			const circle = cell.getAttribute('data-circle') || '';
			if (!hallName || !islandName || !circle) return;
			let hall = hallIndex.get(hallName);
			if (!hall) {
				hall = { name: hallName, islands: [], islandIndex: new Map() };
				hallIndex.set(hallName, hall);
				halls.push(hall);
			}
			let island = hall.islandIndex.get(islandName);
			if (!island) {
				island = { name: islandName, numbers: [], numberSet: new Set() };
				hall.islandIndex.set(islandName, island);
				hall.islands.push(island);
			}
			if (island.numberSet.has(circle)) return;
			island.numberSet.add(circle);
			const label = circle.split('-').pop();
			const num = Number(label);
			island.numbers.push({ circle, label, num: Number.isFinite(num) ? num : Number.MAX_SAFE_INTEGER });
		});
		for (const hall of halls) {
			for (const island of hall.islands) {
				island.numbers.sort((a, b) => a.num - b.num || a.label.localeCompare(b.label, 'ja'));
			}
		}
		const data = { halls };
		this.spaceDataCache[areaKey] = data;
		return data;
	},

	findSpaceInArea(data, value) {
		for (const hall of data.halls) {
			for (const island of hall.islands) {
				for (const number of island.numbers) {
					if (number.circle === value) return { hall, island, number };
				}
			}
		}
		return null;
	},

	pickSpaceNumber(island) {
		if (!island || island.numbers.length === 0) return null;
		return island.numbers.find((n) => n.label === '27') || island.numbers[0];
	},

	getSpaceHallIndex(areaKey, hallName) {
		return SPACE_HALLS.findIndex((option) => option.area === areaKey && option.hall === hallName);
	},

	firstSpaceHallIndex(areaKey) {
		const index = SPACE_HALLS.findIndex((option) => option.area === areaKey);
		return index >= 0 ? index : 0;
	},

	/**
	 * スペース番号選択シートを開く
	 */
	async openSpacePicker(targetId) {
		const input = document.getElementById(targetId);
		const sheet = document.getElementById('spacePicker');
		if (!input || !sheet) return;
		const value = input.value.trim();
		const areaKey = this.getSpaceAreaFromValue(value);
		const hallIndex = value ? -1 : this.firstSpaceHallIndex(areaKey);
		this.spacePickerState = { targetId, areaKey, hallIndex, data: null, hall: null, island: null, number: null };
		this.renderSpaceHallChips();
		openDialog(sheet);
		await this.loadSpacePickerArea(areaKey, { preferredValue: value, hallIndex });
	},

	closeSpacePicker() {
		closeDialog('spacePicker');
		this.spacePickerState = null;
	},

	async loadSpacePickerArea(areaKey, { preferredValue = null, hallIndex = this.firstSpaceHallIndex(areaKey) } = {}) {
		const state = this.spacePickerState;
		if (!state) return;
		const token = ++this.spaceLoadToken;
		state.areaKey = areaKey;
		state.hallIndex = hallIndex;
		state.data = null;
		state.hall = null;
		state.island = null;
		state.number = null;
		this.renderSpaceHallChips();
		this.setSpacePickerLoading(true);
		try {
			const data = await this.loadSpaceArea(areaKey);
			if (this.spacePickerState !== state || this.spaceLoadToken !== token) return;
			state.data = data;
			const found = preferredValue ? this.findSpaceInArea(data, preferredValue) : null;
			if (found) {
				state.hall = found.hall;
				state.island = found.island;
				state.number = found.number;
				state.hallIndex = this.getSpaceHallIndex(areaKey, found.hall.name);
			} else if (data.halls.length > 0) {
				const preferred = SPACE_HALLS[state.hallIndex];
				const hall = data.halls.find((h) => preferred && h.name === preferred.hall) || data.halls[0];
				state.hall = hall;
				state.island = hall.islands[0] || null;
				state.number = this.pickSpaceNumber(state.island);
				const index = this.getSpaceHallIndex(areaKey, hall.name);
				if (index >= 0) state.hallIndex = index;
			}
			this.setSpacePickerLoading(false);
			this.renderSpacePicker();
		} catch (error) {
			if (this.spacePickerState !== state || this.spaceLoadToken !== token) return;
			console.error('Failed to load space picker map:', error);
			this.showSpacePickerError();
		}
	},

	setSpacePickerLoading(loading) {
		const confirm = document.getElementById('spacePickerConfirm');
		if (confirm) confirm.disabled = loading;
		if (!loading) return;
		const island = document.getElementById('spaceIslandDrum');
		const number = document.getElementById('spaceNumberDrum');
		const mini = document.getElementById('spacePickerMini');
		const selected = document.getElementById('spacePickerSelected');
		if (island) island.innerHTML = '<span class="drum-empty">読み込み中…</span>';
		if (number) number.innerHTML = '<span class="drum-empty">…</span>';
		if (mini) mini.textContent = '';
		if (selected) selected.textContent = '読み込み中…';
	},

	showSpacePickerError() {
		const island = document.getElementById('spaceIslandDrum');
		const number = document.getElementById('spaceNumberDrum');
		const mini = document.getElementById('spacePickerMini');
		const selected = document.getElementById('spacePickerSelected');
		const confirm = document.getElementById('spacePickerConfirm');
		if (island) island.innerHTML = '<span class="drum-empty">読み込めません</span>';
		if (number) number.innerHTML = '<span class="drum-empty">—</span>';
		if (mini) mini.textContent = '';
		if (selected) selected.textContent = 'マップを読み込めませんでした';
		if (confirm) confirm.disabled = true;
	},

	renderSpaceHallChips() {
		const chips = document.getElementById('spaceHallChips');
		if (!chips) return;
		const activeIndex = this.spacePickerState?.hallIndex ?? -1;
		chips.innerHTML = SPACE_HALLS.map((option, index) => {
			const active = index === activeIndex;
			const ariaLabel = option.ariaLabel ? ` aria-label="${this.escapeHtml(option.ariaLabel)}"` : '';
			return `<button type="button" class="hall-chip${active ? ' active' : ''}" data-space-hall="${index}"${ariaLabel} aria-pressed="${active}">${this.escapeHtml(option.label)}</button>`;
		}).join('');
	},

	async selectSpaceHall(index) {
		const state = this.spacePickerState;
		const option = SPACE_HALLS[index];
		if (!state || !option) return;
		state.hallIndex = index;
		this.renderSpaceHallChips();
		if (state.areaKey === option.area && state.data) {
			const hall = state.data.halls.find((h) => h.name === option.hall);
			if (!hall || hall === state.hall) return;
			state.hall = hall;
			state.island = hall.islands[0] || null;
			state.number = this.pickSpaceNumber(state.island);
			this.renderSpacePicker();
			return;
		}
		await this.loadSpacePickerArea(option.area, { hallIndex: index });
	},

	renderSpacePicker() {
		const state = this.spacePickerState;
		if (!state || !state.data) return;
		this.renderSpaceHallChips();
		this.renderIslandDrum();
		this.renderNumberDrum();
		this.updateSpacePickerLabels();
		const confirm = document.getElementById('spacePickerConfirm');
		if (confirm) confirm.disabled = !state.number;
		if (!state.number) {
			const mini = document.getElementById('spacePickerMini');
			const selected = document.getElementById('spacePickerSelected');
			if (mini) mini.textContent = '';
			if (selected) selected.textContent = state.data.halls.length ? '未選択' : 'ホールが見つかりません';
		}
	},

	renderIslandDrum() {
		const state = this.spacePickerState;
		if (!state?.hall) {
			const col = document.getElementById('spaceIslandDrum');
			if (col) col.innerHTML = '<span class="drum-empty">—</span>';
			return;
		}
		const islands = state.hall.islands;
		const selectedIndex = Math.max(0, islands.indexOf(state.island));
		this.renderDrumColumn('spaceIslandDrum', islands, selectedIndex, 'island');
	},

	renderNumberDrum() {
		const state = this.spacePickerState;
		if (!state?.island) {
			const col = document.getElementById('spaceNumberDrum');
			if (col) col.innerHTML = '<span class="drum-empty">—</span>';
			return;
		}
		const numbers = state.island.numbers;
		const selectedIndex = Math.max(0, numbers.indexOf(state.number));
		this.renderDrumColumn('spaceNumberDrum', numbers, selectedIndex, 'number');
	},

	renderDrumColumn(colId, items, selectedIndex, kind) {
		const col = document.getElementById(colId);
		if (!col) return;
		if (items.length === 0) {
			col.innerHTML = '<span class="drum-empty">—</span>';
			col.scrollTop = 0;
			return;
		}
		col.innerHTML = items
			.map((item, index) => {
				const active = index === selectedIndex;
				const text = kind === 'island' ? item.name : item.label;
				const label = kind === 'island' ? `島 ${text}` : `番号 ${text}`;
				return `<button type="button" class="drum-row${active ? ' on' : ''}" data-index="${index}" role="option" aria-selected="${active}" tabindex="${active ? '0' : '-1'}" aria-label="${this.escapeHtml(label)}">${this.escapeHtml(text)}</button>`;
			})
			.join('');
		col.scrollTop = selectedIndex * SPACE_DRUM_ROW_HEIGHT;
	},

	updateDrumSelection(colId, index) {
		const col = document.getElementById(colId);
		if (!col) return;
		col.querySelectorAll('.drum-row').forEach((row, i) => {
			const active = i === index;
			row.classList.toggle('on', active);
			row.setAttribute('aria-selected', String(active));
			row.tabIndex = active ? 0 : -1;
		});
	},

	updateSpacePickerLabels() {
		const state = this.spacePickerState;
		if (!state?.hall || !state.island || !state.number) return;
		const mini = document.getElementById('spacePickerMini');
		const selected = document.getElementById('spacePickerSelected');
		const hallLabel = SPACE_HALLS[state.hallIndex]?.ariaLabel || state.hall.name;
		if (mini) mini.textContent = `${hallLabel} / ${state.island.name} / ${state.number.label}`;
		if (selected) selected.textContent = state.number.circle;
	},

	onDrumScroll(kind) {
		const state = this.spacePickerState;
		if (!state || !state.data || !state.hall || !state.island) return;
		const colId = kind === 'island' ? 'spaceIslandDrum' : 'spaceNumberDrum';
		const col = document.getElementById(colId);
		if (!col) return;
		const items = kind === 'island' ? state.hall.islands : state.island.numbers;
		if (!items.length) return;
		const index = Math.max(0, Math.min(items.length - 1, Math.round(col.scrollTop / SPACE_DRUM_ROW_HEIGHT)));
		if (kind === 'island') {
			const island = items[index];
			if (island === state.island) return;
			state.island = island;
			state.number = this.pickSpaceNumber(island);
			this.updateDrumSelection('spaceIslandDrum', index);
			this.renderNumberDrum();
			this.updateSpacePickerLabels();
		} else {
			const number = items[index];
			if (number === state.number) return;
			state.number = number;
			this.updateDrumSelection('spaceNumberDrum', index);
			this.updateSpacePickerLabels();
		}
	},

	selectDrumRow(kind, index) {
		const state = this.spacePickerState;
		if (!state || !state.data || !state.hall) return;
		const items = kind === 'island' ? state.hall.islands : state.island?.numbers;
		const item = items?.[index];
		if (!item) return;
		const col = document.getElementById(kind === 'island' ? 'spaceIslandDrum' : 'spaceNumberDrum');
		if (kind === 'island') {
			if (item !== state.island) {
				state.island = item;
				state.number = this.pickSpaceNumber(item);
				this.updateDrumSelection('spaceIslandDrum', index);
				this.renderNumberDrum();
				this.updateSpacePickerLabels();
			}
		} else if (item !== state.number) {
			state.number = item;
			this.updateDrumSelection('spaceNumberDrum', index);
			this.updateSpacePickerLabels();
		}
		if (col) col.scrollTop = index * SPACE_DRUM_ROW_HEIGHT;
	},

	confirmSpacePicker() {
		const state = this.spacePickerState;
		if (!state || !state.number) return;
		const input = document.getElementById(state.targetId);
		if (input) input.value = state.number.circle;
		this.closeSpacePicker();
	},

	/**
	 * チェック状態切り替え
	 */
	toggleCheck(id) {
		Storage.toggleCheck(id);
		this.renderCircleList();
	},

	/**
	 * サークル追加
	 */
	handleAddCircle(e) {
		e.preventDefault();

		const spaceInput = document.getElementById('spaceNumber');
		const space = spaceInput.value.trim();
		if (!space) {
			this.showToast('スペース番号を選択してください', 2);
			spaceInput.focus();
			return;
		}
		const circle = {
			name: document.getElementById('circleName').value.trim(),
			space,
			day: document.getElementById('circleDay').value,
			genre: document.getElementById('circleGenre').value.trim(),
			memo: document.getElementById('circleMemo').value.trim(),
			priority: document.getElementById('circlePriority').value,
			purchases: this.collectBuyRows('add'),
		};

		Storage.addCircle(circle);
		e.target.reset();
		this.setBuyRows('add', []);
		this.showToast('サークルを追加しました', 0);
		this.switchTab('list');
		this.renderCircleList();

		// 追加したカードはリスト末尾にあるため、スクロール位置を引き継がず画面中央に表示する
		const addedCard = document.querySelector(`.circle-card[data-id="${circle.id}"]`);
		if (addedCard) {
			addedCard.scrollIntoView({ block: 'center' });
		}
	},

	/**
	 * 編集モーダルを開く
	 */
	openEditModal(id) {
		const circles = Storage.getCircles();
		const circle = circles.find((c) => c.id === id);
		if (!circle) return;

		document.getElementById('editCircleId').value = circle.id;
		document.getElementById('editCircleName').value = circle.name;
		document.getElementById('editSpaceNumber').value = circle.space;
		document.getElementById('editCircleDay').value = circle.day;
		document.getElementById('editCircleGenre').value = circle.genre || '';
		document.getElementById('editCircleMemo').value = circle.memo || '';
		document.getElementById('editCirclePriority').value = circle.priority;
		this.setBuyRows('edit', circle.purchases || []);

		openDialog('editModal');
	},

	/**
	 * 編集モーダルを閉じる
	 */
	closeEditModal() {
		closeDialog('editModal');
	},

	/**
	 * サークル編集
	 */
	handleEditCircle(e) {
		e.preventDefault();

		const spaceInput = document.getElementById('editSpaceNumber');
		const space = spaceInput.value.trim();
		if (!space) {
			this.showToast('スペース番号を選択してください', 2);
			spaceInput.focus();
			return;
		}
		const id = document.getElementById('editCircleId').value;
		const updates = {
			name: document.getElementById('editCircleName').value.trim(),
			space,
			day: document.getElementById('editCircleDay').value,
			genre: document.getElementById('editCircleGenre').value.trim(),
			memo: document.getElementById('editCircleMemo').value.trim(),
			priority: document.getElementById('editCirclePriority').value,
			purchases: this.collectBuyRows('edit'),
		};

		Storage.updateCircle(id, updates);
		this.closeEditModal();
		this.showToast('サークルを更新しました', 0);
		this.renderCircleList();
	},

	/**
	 * サークル削除
	 */
	handleDeleteCircle() {
		if (!confirm('このサークルを削除しますか？')) return;

		const id = document.getElementById('editCircleId').value;
		Storage.deleteCircle(id);
		this.closeEditModal();
		this.showToast('サークルを削除しました', 0);
		this.renderCircleList();
	},

	/**
	 * データエクスポート
	 */
	exportData() {
		const data = Storage.exportData();
		const blob = new Blob([data], { type: 'application/json' });
		const url = URL.createObjectURL(blob);

		const a = document.createElement('a');
		a.href = url;
		a.download = `circles_${Storage.getCurrentEvent()}_${new Date().toISOString().slice(0, 10)}.json`;
		a.click();

		setTimeout(() => URL.revokeObjectURL(url), 1000);
		this.showToast('エクスポートしました', 0);
	},

	/**
	 * データインポート
	 */
	importData(e) {
		const file = e.target.files[0];
		if (!file) return;

		const reader = new FileReader();
		reader.onload = (event) => {
			const result = Storage.importData(event.target.result);
			if (result.success) {
				this.showToast(`${result.imported}件のサークルをインポートしました`, 0);
				this.renderCircleList();
			} else {
				this.showToast(`インポートに失敗しました: ${result.error}`, 2);
			}
		};
		reader.readAsText(file);
		e.target.value = '';
	},

	/**
	 * 全データ削除
	 */
	clearAllData() {
		if (!confirm('全てのデータを削除しますか？この操作は取り消せません。')) return;
		if (!confirm('本当に削除しますか？')) return;

		Storage.clearAll();
		this.showToast('全データを削除しました', 0);
		this.renderCircleList();
	},

	/**
	 * オンライン状態更新
	 */
	updateOnlineStatus() {
		const status = document.getElementById('onlineStatus');
		if (status) {
			if (navigator.onLine) {
				status.innerHTML = '<svg class="icon icon-sm"><use href="#icon-wifi"/></svg> オンライン';
				status.classList.remove('offline');
			} else {
				status.innerHTML = '<svg class="icon icon-sm"><use href="#icon-wifi-off"/></svg> オフライン';
				status.classList.add('offline');
			}
		}
	},

	/**
	 * キャッシュ状態確認
	 */
	async checkCacheStatus() {
		const status = document.getElementById('cacheStatus');
		if (!status) return;

		if ('caches' in window) {
			try {
				const cacheNames = await caches.keys();
				if (cacheNames.length > 0) {
					status.textContent = 'キャッシュ状態: オフライン対応済み';
				} else {
					status.textContent = 'キャッシュ状態: 準備中...';
				}
			} catch (e) {
				status.textContent = 'キャッシュ状態: 確認エラー';
			}
		} else {
			status.textContent = 'キャッシュ状態: 非対応ブラウザ';
		}
	},

	/**
	 * アプリを強制更新（キャッシュクリア＋リロード）
	 */
	async forceUpdate() {
		if (!confirm('アプリを最新版に更新します。\nページが再読み込みされます。よろしいですか？')) {
			return;
		}

		this.showToast('更新中...', 1);

		try {
			// Service Workerの登録を解除
			if ('serviceWorker' in navigator) {
				const registrations = await navigator.serviceWorker.getRegistrations();
				for (const reg of registrations) {
					await reg.unregister();
				}
			}

			// すべてのキャッシュを削除
			if ('caches' in window) {
				const cacheNames = await caches.keys();
				await Promise.all(cacheNames.map((name) => caches.delete(name)));
			}

			// 少し待ってからリロード（キャッシュなしで取得）
			setTimeout(() => {
				location.reload();
			}, 500);
		} catch (e) {
			console.error('Force update failed:', e);
			this.showToast('更新に失敗しました', 2);
		}
	},

	/**
	 * トースト表示
	 */
	showToast(message, index = 0, options = {}) {
		const toast = document.getElementById('toast');
		if (!toast) return;
		clearTimeout(this.toastTimer);

		const status = getToastStatus(index);
		const icon = getToastIcon(index);
		const color = getToastColor(index);
		const actionHtml = options.actionLabel
			? `<button type="button" class="toast-action">${this.escapeHtml(options.actionLabel)}</button>`
			: '';
		const toastHtml = `
			<div id="toast-header" class="toast-header">
				<svg class="icon icon-sm" style="color: ${color}">
					<use href="#${icon}" />
				</svg>
				<strong class="toast-status" style="color: ${color}">${status}</strong>
				<button type="button" class="btn-close" aria-label="通知を閉じる"></button>
			</div>
			<div id="toast-body" class="toast-body${options.actionLabel ? ' has-action' : ''}">
				<span class="toast-message">${this.escapeHtml(message)}</span>
				${actionHtml}
			</div>`;
		toast.innerHTML = toastHtml;

		// Show toast with custom animation
		toast.classList.remove('hiding');
		toast.classList.add('show');

		const closeBtn = toast.querySelector('.btn-close');
		if (closeBtn) {
			closeBtn.addEventListener('click', () => this.hideToast(toast));
		}
		const actionBtn = toast.querySelector('.toast-action');
		if (actionBtn) {
			actionBtn.addEventListener('click', () => {
				this.hideToast(toast);
				if (typeof options.onAction === 'function') options.onAction();
			});
		}

		const delay = options.duration ?? (index === 2 ? 5000 : 3000);
		this.toastTimer = setTimeout(() => this.hideToast(toast), delay);
	},

	/**
	 * トーストを隠す
	 */
	hideToast(toast) {
		if (!toast) return;
		clearTimeout(this.toastTimer);
		toast.classList.add('hiding');
		this.toastTimer = setTimeout(() => {
			toast.classList.remove('show', 'hiding');
		}, 300);
	},

	/**
	 * HTMLエスケープ
	 */
	escapeHtml(text) {
		return String(text ?? '')
			.replace(/&/g, '&amp;')
			.replace(/</g, '&lt;')
			.replace(/>/g, '&gt;')
			.replace(/"/g, '&quot;')
			.replace(/'/g, '&#39;');
	},

	/**
	 * 金額表示
	 */
	formatYen(amount) {
		const value = Math.max(0, Math.floor(Number(amount) || 0));
		return `¥${value.toLocaleString('ja-JP')}`;
	},

	/**
	 * マップ管理リストを更新
	 */
	async updateMapManagementList() {
		const container = document.getElementById('mapManagementList');
		if (!container) return;

		const areas = [
			{ key: 'east123', name: '東1-3ホール' },
			{ key: 'east7', name: '東7ホール' },
			{ key: 'west12', name: '西1-2ホール' },
			{ key: 'south12', name: '南1-2ホール' },
		];

		container.innerHTML = '';

		for (const area of areas) {
			const row = document.createElement('div');
			row.className = 'settings-row';

			const icon = document.createElement('span');
			icon.className = 'settings-icon';
			icon.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M12 20.8s6.3-5.4 6.3-10.3a6.3 6.3 0 1 0-12.6 0C5.7 15.4 12 20.8 12 20.8z"/><circle cx="12" cy="10.5" r="2.2"/></svg>`;

			let hasCustomMap = false;
			let pageInfo = '';
			try {
				if (Storage.MapData) {
					const pageCount = await Storage.MapData.getPageCount(area.key);
					if (pageCount > 0) {
						hasCustomMap = true;
						pageInfo = `（${pageCount}ページ）`;
					} else {
						const blob = await Storage.MapData.getImage(area.key);
						if (blob) {
							hasCustomMap = true;
							pageInfo = '（単一画像）';
						}
					}
				}
			} catch (e) {
				console.error('Failed to check map:', e);
			}

			const main = document.createElement(hasCustomMap ? 'div' : 'span');
			main.className = 'settings-main';

			const label = document.createElement('span');
			label.className = 'settings-label';
			label.textContent = area.name;

			if (hasCustomMap) {
				const head = document.createElement('div');
				head.className = 'settings-map-head';
				const deleteBtn = document.createElement('button');
				deleteBtn.type = 'button';
				deleteBtn.className = 'settings-mini-btn';
				deleteBtn.textContent = '削除';
				deleteBtn.setAttribute('aria-label', `${area.name}のカスタムマップを削除`);
				deleteBtn.addEventListener('click', () => this.deleteMapFromSettings(area.key, area.name));
				head.append(label, deleteBtn);

				const pill = document.createElement('span');
				pill.className = 'settings-pill settings-pill-custom';
				pill.textContent = `カスタム${pageInfo}`;
				main.append(head, pill);
				row.append(icon, main);
			} else {
				main.appendChild(label);
				const aside = document.createElement('span');
				aside.className = 'settings-aside';
				const pill = document.createElement('span');
				pill.className = 'settings-pill';
				pill.textContent = 'デフォルト';
				aside.appendChild(pill);
				row.append(icon, main, aside);
			}

			container.appendChild(row);
		}
	},

	/**
	 * 設定画面からマップを削除
	 */
	async deleteMapFromSettings(areaKey, areaName) {
		if (!confirm(`${areaName}のカスタムマップを削除しますか？`)) return;

		try {
			if (Storage.MapData) {
				await Storage.MapData.deleteAllPages(areaKey);
				this.showToast(`${areaName}のマップを削除しました`, 0);
				this.updateMapManagementList();
			}
		} catch (e) {
			console.error('Failed to delete map:', e);
			this.showToast('削除に失敗しました', 2);
		}
	},

	/**
	 * すべてのマップデータをリセット
	 */
	async resetAllMaps() {
		if (!confirm('すべてのカスタムマップデータを削除しますか？\nこの操作は取り消せません。')) return;

		try {
			// IndexedDBのマップデータベースを完全に削除（現在イベントのDB）
			await new Promise((resolve, reject) => {
				const request = indexedDB.deleteDatabase(Storage.MapData.getDBName());
				request.onsuccess = () => resolve();
				request.onerror = () => reject(request.error);
				request.onblocked = () => {
					console.warn('Database deletion blocked');
					resolve();
				};
			});

			this.showToast('すべてのマップデータを削除しました', 0);
			this.updateMapManagementList();

			// マップビューアをリロード
			if (typeof MapViewer !== 'undefined' && MapViewer.initialized) {
				MapViewer.loadMap(MapViewer.currentMapKey);
			}
		} catch (e) {
			console.error('Failed to reset all maps:', e);
			this.showToast('リセットに失敗しました', 2);
		}
	},
};

// アプリ初期化
document.addEventListener('DOMContentLoaded', () => App.init());
