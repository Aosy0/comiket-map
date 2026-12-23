const toastInfo = [
	{ status: '完了', icon: 'icon-check', color: 'var(--priority-low)' },
	{ status: '処理中', icon: 'icon-renew', color: 'var(--priority-medium)' },
	{ status: 'エラー', icon: 'icon-alert', color: 'var(--priority-high)' },
];

const getToastStatus = (index) => {
	return toastInfo[index].status;
};

const getToastIcon = (index) => {
	return toastInfo[index].icon;
};

const getToastColor = (index) => {
	return toastInfo[index].color;
};
