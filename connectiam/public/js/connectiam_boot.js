(function() {
	try {
		var ws = '';
		if (typeof frappe !== 'undefined' && frappe.boot && frappe.boot.connectiam_workspace) {
			ws = String(frappe.boot.connectiam_workspace || '');
		} else if (typeof localStorage !== 'undefined') {
			ws = String(localStorage.getItem('connectiam_workspace') || '');
		}
		if (typeof window !== 'undefined') {
			window.connectiam_workspace = ws;
		}
		if (typeof localStorage !== 'undefined') {
			localStorage.setItem('connectiam_workspace', ws);
		}
	} catch (e) {
		// no-op
	}
})();
