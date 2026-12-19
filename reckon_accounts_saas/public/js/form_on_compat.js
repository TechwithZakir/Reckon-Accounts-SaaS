// frappe.ui.form.on takes three arguments: (doctype, fieldname, handler). ERPNext
// registers one handler for several events by listing the event names first and the
// function last, so with four arguments the second event name lands in `handler`.
// Frappe then stores a string where a function belongs, and the first time that event
// fires, calling it throws "is not a function" out of the form's own render, so the
// form never draws and the page stays blank.
//
// ERPNext's quotation.js does exactly this for "items_on_form_rendered" and
// "packed_items_on_form_rendered", which is why the Quotation form would not open.
// This restores what the caller meant: the same function registered for each event.
//
// Loaded through app_include_js so it runs with the Desk, before any doctype script.
(function () {
    function patch() {
        if (!window.frappe || !frappe.ui || !frappe.ui.form || typeof frappe.ui.form.on !== "function") {
            return false;
        }
        if (frappe.ui.form.__reckonFormOnCompat) return true;

        var original = frappe.ui.form.on;

        function on(doctype, fieldname, handler) {
            if (arguments.length > 3) {
                var rest = Array.prototype.slice.call(arguments, 1);
                var fn = rest[rest.length - 1];
                if (typeof fn === "function") {
                    rest.slice(0, -1).forEach(function (event) {
                        if (typeof event === "string") original.call(frappe.ui.form, doctype, event, fn);
                    });
                    return;
                }
            }
            return original.apply(frappe.ui.form, arguments);
        }

        frappe.ui.form.on = frappe.ui.form.on_change = on;
        frappe.ui.form.__reckonFormOnCompat = true;
        return true;
    }

    if (!patch()) {
        // The Desk bundle defines the API; wait for it if this file somehow ran first.
        document.addEventListener("DOMContentLoaded", patch);
    }
})();
