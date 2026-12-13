// Resume Builder page: autosave with live preview, design picker, AI writing help.
// Without JavaScript the form still works (Save / Add / Remove buttons submit it).

(function () {

    "use strict";

    var form = document.getElementById("builder-form");
    if (!form) { return; }

    var status = document.getElementById("save-status");
    var preview = document.getElementById("builder-preview");
    var checklist = document.getElementById("builder-checklist");
    var timer = null;
    var pending = false;
    var saving = null;

    function setStatus(icon, text) {
        if (!status) { return; }
        status.innerHTML = "";
        var i = document.createElement("i");
        i.className = "fa-solid " + icon;
        i.setAttribute("aria-hidden", "true");
        status.appendChild(i);
        status.appendChild(document.createTextNode(" " + text));
    }

    function save() {

        pending = false;
        clearTimeout(timer);
        setStatus("fa-spinner fa-spin", "Saving...");

        saving = fetch(form.getAttribute("data-autosave"), {
            method: "POST",
            body: new FormData(form),
            credentials: "same-origin",
            headers: { "Accept": "application/json" }
        }).then(function (response) {
            return response.json().then(function (data) { return { ok: response.ok, data: data }; });
        }).then(function (result) {
            if (!result.ok || !result.data.saved) {
                setStatus("fa-triangle-exclamation", result.data.error || "Not saved. Use the Save draft button.");
                return;
            }
            preview.innerHTML = result.data.html;
            checklist.innerHTML = result.data.checklist;
            setStatus("fa-cloud", "Saved");
        }).catch(function () {
            setStatus("fa-triangle-exclamation", "Not saved (connection problem). Use the Save draft button.");
        });

        return saving;
    }

    function later() {
        pending = true;
        setStatus("fa-pen", "Editing...");
        clearTimeout(timer);
        timer = setTimeout(save, 900);
    }

    function flush() {
        if (pending) { return save(); }
        return saving || Promise.resolve();
    }

    form.addEventListener("input", later);

    // Design picker: the radios live outside the <form> (form="builder-form")

    document.querySelectorAll("input[name='template'][form='builder-form']").forEach(function (radio) {
        radio.addEventListener("change", function () {
            document.querySelectorAll(".template-picker .template-chip").forEach(function (label) {
                label.classList.toggle("active", label.contains(radio) && radio.checked);
            });
            save();
        });
    });

    // Downloads and "Save as version" use the saved draft, so save first

    document.querySelectorAll("[data-builder-download]").forEach(function (link) {
        link.addEventListener("click", function (event) {
            if (!pending) { return; }
            event.preventDefault();
            flush().then(function () { window.location.href = link.href; });
        });
    });

    var finish = document.querySelector("[data-builder-finish]");
    if (finish) {
        finish.addEventListener("submit", function (event) {
            if (!pending) { return; }
            event.preventDefault();
            flush().then(function () { finish.submit(); });
        });
    }

    // Leaving the page with unsaved typing: send it in the background

    window.addEventListener("pagehide", function () {
        if (pending && navigator.sendBeacon) {
            navigator.sendBeacon(form.getAttribute("data-autosave"), new FormData(form));
        }
    });

    // Full submits (Add / Remove / Save) replace the timer
    form.addEventListener("submit", function () { pending = false; clearTimeout(timer); });

    // -----------------------------------------
    // AI writing help
    // -----------------------------------------

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) { node.className = className; }
        if (text) { node.textContent = text; }
        return node;
    }

    function showSuggestion(box, target, result) {

        box.innerHTML = "";
        box.hidden = false;
        box.setAttribute("data-state", result.error ? "error" : "ready");

        if (result.error) {
            box.appendChild(el("p", "small", result.error));
            return;
        }

        box.appendChild(el("p", "section-label", result.ai ? "Suggested wording (check it before using)" : "Your notes, tidied up"));
        box.appendChild(el("div", "assist-text", result.text));

        if (result.warnings && result.warnings.length) {
            var list = el("ul", "list");
            result.warnings.forEach(function (w) {
                var li = el("li", "small");
                var icon = el("i", "fa-solid fa-triangle-exclamation");
                icon.setAttribute("aria-hidden", "true");
                icon.style.color = "var(--ok)";
                li.appendChild(icon);
                li.appendChild(el("span", "", " " + w));
                list.appendChild(li);
            });
            box.appendChild(list);
        }

        var actions = el("div", "actions");
        var use = el("button", "btn btn-primary btn-sm", "Use this");
        use.type = "button";
        use.addEventListener("click", function () {
            target.value = result.text;
            box.hidden = true;
            target.focus();
            later();
        });
        var dismiss = el("button", "btn btn-ghost btn-sm", "Keep mine");
        dismiss.type = "button";
        dismiss.addEventListener("click", function () { box.hidden = true; });
        actions.appendChild(use);
        actions.appendChild(dismiss);
        box.appendChild(actions);
    }

    // One handler for all "Help me write this" buttons, including rows added later (voice mode)

    form.addEventListener("click", function (event) {

        var button = event.target.closest("[data-assist]");
        if (!button || button.disabled) { return; }

        (function () {

            var target = document.getElementById(button.getAttribute("data-target"));
            var box = document.querySelector("[data-assist-for='" + button.getAttribute("data-target") + "']");
            if (!target || !box) { return; }

            var data = new FormData(form);
            data.append("kind", button.getAttribute("data-assist"));
            data.append("section", button.getAttribute("data-section") || "");
            data.append("index", button.getAttribute("data-index") || "0");

            var label = button.innerHTML;
            button.disabled = true;
            button.textContent = "Writing...";

            fetch(form.getAttribute("data-assist-url"), {
                method: "POST", body: data, credentials: "same-origin", headers: { "Accept": "application/json" }
            }).then(function (response) {
                return response.json();
            }).then(function (result) {
                showSuggestion(box, target, result.error && !result.text ? { error: result.error } : result);
            }).catch(function () {
                showSuggestion(box, target, { error: "Could not reach the server. Please try again." });
            }).then(function () {
                button.disabled = false;
                button.innerHTML = label;
            });
        })();
    });

    // After Add / Remove, scroll back to that section and focus its newest row

    var scroll = document.querySelector("[data-scroll-to]");
    if (scroll) {
        var section = document.getElementById(scroll.getAttribute("data-scroll-to"));
        if (section) {
            section.scrollIntoView({ block: "start" });
            var fields = section.querySelectorAll("input.input, textarea.input");
            var cards = section.querySelectorAll(".entry-card, .skill-row");
            var last = cards.length ? cards[cards.length - 1].querySelector("input.input, textarea.input") : fields[0];
            if (last) { last.focus({ preventScroll: true }); }
        }
    }

})();
