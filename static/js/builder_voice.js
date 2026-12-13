// Resume Builder voice mode: the page asks one question at a time (on screen and aloud),
// the user answers by speaking, and the answer is written into the right form field.
// Spoken commands: "skip", "back", "repeat", "stop", and "done" to end a long answer.
// Every answer lands in a normal form field, so the user can correct it by typing,
// and the form's autosave / live preview work exactly as with typing.

(function () {

    "use strict";

    var panel = document.getElementById("voice-panel");
    var form = document.getElementById("builder-form");
    if (!panel || !form) { return; }

    function $(selector) { return panel.querySelector(selector); }

    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!Recognition) {
        $("[data-voice-unsupported]").hidden = false;
        $("[data-voice-start-row]").hidden = true;
        return;
    }

    var voiceUrl = panel.getAttribute("data-voice-url");
    var maxEntries = parseInt(panel.getAttribute("data-max-entries") || "8", 10);
    var startButton = $("[data-voice-start]");

    var steps = [];
    var pos = 0;
    var running = false;
    var recognition = null;
    var command = null;
    var silences = 0;
    var started = false;

    var DONE = /\b(i'?m done|i am done|that'?s (it|all)|that is (it|all)|done|finished)[.!]?$/i;
    var MONTHS = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?$/i;

    // -----------------------------------------
    // Screen
    // -----------------------------------------

    function show(step) {
        $("[data-voice-live]").hidden = false;
        $("[data-voice-step]").textContent = step.group || "";
        $("[data-voice-question]").textContent = step.ask;
        $("[data-voice-heard]").textContent = "";
        if (step.field) { highlight(step.field); }
    }

    function setState(text, listening) {
        $("[data-voice-state]").textContent = text;
        panel.classList.toggle("voice-listening", !!listening);
    }

    function heard(text) { $("[data-voice-heard]").textContent = text; }

    var highlighted = null;

    function highlight(id) {
        var field = document.getElementById(id);
        if (highlighted) { highlighted.classList.remove("voice-target"); }
        highlighted = field ? (field.closest(".field") || field) : null;
        if (highlighted) {
            highlighted.classList.add("voice-target");
            highlighted.scrollIntoView({ block: "center", behavior: "smooth" });
        }
    }

    function setField(id, value, append) {
        var field = document.getElementById(id);
        if (!field) { return; }
        field.value = append && field.value.trim() ? field.value.trim() + (field.tagName === "TEXTAREA" ? "\n" : ", ") + value : value;
        field.dispatchEvent(new Event("input", { bubbles: true }));   // autosave + live preview
    }

    function filled(id) {
        var field = document.getElementById(id);
        return !!(field && field.value.trim());
    }

    // -----------------------------------------
    // Speaking and listening
    // -----------------------------------------

    function speak(text) {
        if (!$("[data-voice-read]").checked || !window.speechSynthesis) { return Promise.resolve(); }
        return new Promise(function (resolve) {
            var finished = false;
            function done() { if (!finished) { finished = true; resolve(); } }
            window.speechSynthesis.cancel();
            var utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = "en-IN";
            utterance.onend = done;
            utterance.onerror = done;
            setTimeout(done, 2000 + text.length * 90);      // some browsers never fire onend
            setState("Speaking...", false);
            window.speechSynthesis.speak(utterance);
        });
    }

    function listen(long) {
        return new Promise(function (resolve) {
            var finals = [];
            var error = null;
            var r = new Recognition();
            recognition = r;
            r.lang = "en-IN";
            r.interimResults = true;
            r.continuous = !!long;
            r.onresult = function (event) {
                var interim = "";
                for (var i = event.resultIndex; i < event.results.length; i++) {
                    var text = event.results[i][0].transcript.trim();
                    if (event.results[i].isFinal) { finals.push(text); } else { interim += text + " "; }
                }
                heard((finals.join(" / ") + " " + interim).trim());
                if (long && finals.length && DONE.test(finals[finals.length - 1])) { r.stop(); }
            };
            r.onerror = function (event) { error = event.error; };
            r.onend = function () { recognition = null; resolve({ finals: finals, error: error }); };
            $("[data-voice-cmd=done]").hidden = !long;
            setState(long ? "Listening... pause between points, and say \"done\" when you have finished." : "Listening...", true);
            try { r.start(); } catch (e) { resolve({ finals: [], error: "start" }); }
        });
    }

    function commandOf(text) {
        var t = text.toLowerCase().replace(/[^a-z' ]/g, "").trim();
        if (/^(skip|skip it|skip this|next|next question|pass)$/.test(t)) { return "skip"; }
        if (/^(back|go back|previous|previous question)$/.test(t)) { return "back"; }
        if (/^(repeat|say again|again|repeat that|repeat the question|pardon)$/.test(t)) { return "repeat"; }
        if (/^(stop|pause|stop voice|stop listening)$/.test(t)) { return "stop"; }
        return null;
    }

    // The server spells technical words the resume way ("my sql" -> MySQL)
    function clean(text, kind) {
        var data = new FormData();
        data.append("csrf_token", form.querySelector("[name=csrf_token]").value);
        data.append("text", text);
        data.append("kind", kind || "text");
        return fetch(voiceUrl, { method: "POST", body: data, credentials: "same-origin", headers: { "Accept": "application/json" } })
            .then(function (response) { return response.ok ? response.json() : null; })
            .catch(function () { return null; });
    }

    function capFirst(text) { return text ? text.charAt(0).toUpperCase() + text.slice(1) : text; }

    function titleCase(text) {
        return text.split(/\s+/).map(function (w) { return w ? w.charAt(0).toUpperCase() + w.slice(1) : w; }).join(" ");
    }

    // -----------------------------------------
    // Form rows (voice adds a row when the user says they have another one)
    // -----------------------------------------

    function cardIndex(card, section) {
        var input = card.querySelector("[name^='" + section + "-']");
        var match = input && input.name.match(/-(\d+)-/);
        return match ? parseInt(match[1], 10) : -1;
    }

    function isEmpty(card) {
        return Array.prototype.every.call(card.querySelectorAll("input.input, textarea.input"), function (f) { return !f.value.trim(); });
    }

    // Index of an empty row for this section, creating one if needed (-1 when the maximum is reached)
    function emptyEntry(section, label) {
        var cards = Array.prototype.slice.call(document.querySelectorAll("#" + section + " .entry-card"));
        for (var i = 0; i < cards.length; i++) {
            if (isEmpty(cards[i])) { return cardIndex(cards[i], section); }
        }
        if (!cards.length || cards.length >= maxEntries) { return -1; }

        var last = cards[cards.length - 1];
        var old = cardIndex(last, section);
        var next = Math.max.apply(null, cards.map(function (c) { return cardIndex(c, section); })) + 1;
        if (next >= maxEntries) { return -1; }

        var copy = last.cloneNode(true);
        var from = section + "-" + old + "-";
        var to = section + "-" + next + "-";
        copy.querySelectorAll("[data-dictate]").forEach(function (b) { b.remove(); });
        copy.querySelectorAll("*").forEach(function (node) {
            ["id", "name", "for", "data-target", "data-assist-for", "data-dictate-status"].forEach(function (attr) {
                var value = node.getAttribute(attr);
                if (value && value.indexOf(from) === 0) { node.setAttribute(attr, to + value.slice(from.length)); }
            });
            if (node.hasAttribute("data-index")) { node.setAttribute("data-index", String(next)); }
            if (node.getAttribute("value") === "remove:" + section + ":" + old) {
                node.setAttribute("value", "remove:" + section + ":" + next);
                node.setAttribute("aria-label", "Remove " + label.toLowerCase() + " " + (cards.length + 1));
            }
        });
        copy.querySelectorAll("input.input").forEach(function (f) { f.value = ""; f.setAttribute("value", ""); });
        copy.querySelectorAll("textarea").forEach(function (f) { f.value = ""; f.textContent = ""; });
        copy.querySelectorAll(".assist-box").forEach(function (b) { b.hidden = true; b.innerHTML = ""; b.removeAttribute("data-state"); });
        var title = copy.querySelector(".entry-head strong");
        if (title) { title.textContent = label + " " + (cards.length + 1); }
        var legend = copy.querySelector("legend");
        if (legend) { legend.textContent = label + " " + (cards.length + 1); }
        last.after(copy);
        return next;
    }

    // -----------------------------------------
    // Kinds of questions
    // -----------------------------------------

    function textStep(group, id, ask, options) {
        options = options || {};
        return {
            group: group, ask: ask, field: id, optional: options.optional,
            skipIf: options.skipIfFilled ? function () { return filled(id); } : null,
            answer: function (text) {
                if (options.optional && /^(no|none|nothing|not now|no thanks|nope)\.?$/i.test(text.trim())) {
                    heard("Left empty.");
                    return Promise.resolve(true);
                }
                return clean(text).then(function (result) {
                    var value = (result && result.text) || text;
                    value = options.title ? titleCase(value) : capFirst(value);
                    setField(id, value.replace(/[.]$/, ""));
                    heard("Written: " + value);
                    return true;
                });
            }
        };
    }

    // "flask socket io and my sql" -> "Flask, Socket.IO, MySQL"
    function toolsStep(group, id, ask) {
        return {
            group: group, ask: ask, field: id, optional: true,
            answer: function (text) {
                return clean(text, "skills").then(function (result) {
                    var names = result ? (result.skills || []).concat((result.other || []).map(capFirst)) : [];
                    var value = names.length ? names.join(", ") : capFirst(text);
                    setField(id, value);
                    heard("Written: " + value);
                    return true;
                });
            }
        };
    }

    function emailStep(group, id) {
        var step = {
            group: group, ask: "What is your email address? You can say \"at\" and \"dot\".", field: id, tries: 0,
            skipIf: function () { return filled(id); },
            answer: function (text) {
                var email = text.toLowerCase()
                    .replace(/\bat the rate( of)?\b/g, "@").replace(/\s+at\s+/g, "@")
                    .replace(/\bdot\b/g, ".").replace(/\bunderscore\b/g, "_").replace(/\b(dash|hyphen)\b/g, "-")
                    .replace(/\s+/g, "").replace(/\.$/, "");
                if (/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/.test(email)) {
                    setField(id, email);
                    heard("Written: " + email);
                    return Promise.resolve(true);
                }
                step.tries += 1;
                if (step.tries >= 2) {
                    heard("I could not get the email address. Please type it in the Email box later.");
                    return speak("Please type your email later.").then(function () { return true; });
                }
                heard("\"" + text + "\" does not look like an email address. Please try again, slowly.");
                return speak("That did not look like an email address. Please say it again, slowly.").then(function () { return false; });
            }
        };
        return step;
    }

    function phoneStep(group, id) {
        var step = {
            group: group, ask: "What is your phone number?", field: id, tries: 0,
            skipIf: function () { return filled(id); },
            answer: function (text) {
                var phone = text.replace(/\bplus\b/gi, "+").replace(/[^\d+]/g, "");
                var digits = phone.replace(/\D/g, "");
                if (digits.length >= 7 && digits.length <= 15) {
                    if (digits.length === 12 && phone.charAt(0) === "+" && digits.indexOf("91") === 0) {
                        phone = "+91 " + digits.slice(2, 7) + " " + digits.slice(7);
                    } else if (digits.length === 10 && phone.charAt(0) !== "+") {
                        phone = digits.slice(0, 5) + " " + digits.slice(5);
                    }
                    setField(id, phone);
                    heard("Written: " + phone);
                    return Promise.resolve(true);
                }
                step.tries += 1;
                if (step.tries >= 2) { heard("Please type your phone number later."); return Promise.resolve(true); }
                heard("I heard \"" + text + "\". Please say the digits again.");
                return speak("Please say the digits again.").then(function () { return false; });
            }
        };
        return step;
    }

    function datesStep(group, startId, endId, ask) {
        return {
            group: group, ask: ask, field: startId, optional: true,
            answer: function (text) {
                if (/^(no|none|skip|nothing)\.?$/i.test(text.trim())) { return Promise.resolve(true); }
                var parts = text.replace(/\b(from|since|in the year|year)\b/gi, " ").trim()
                    .split(/\s+(?:to|till|until|through|-|–)\s+/i);
                function tidy(value) {
                    value = (value || "").trim().replace(/[.]$/, "");
                    if (/^(present|now|currently|ongoing|today|till now)$/i.test(value)) { return "Present"; }
                    return value.split(/\s+/).map(function (w) { return MONTHS.test(w) ? capFirst(w.toLowerCase()) : w; }).join(" ");
                }
                setField(startId, tidy(parts[0]));
                setField(endId, tidy(parts.slice(1).join(" ")));
                heard("Written: " + tidy(parts[0]) + (parts[1] ? " to " + tidy(parts.slice(1).join(" ")) : ""));
                return Promise.resolve(true);
            }
        };
    }

    function longStep(group, id, ask) {
        return {
            group: group, ask: ask, field: id, long: true,
            answer: function (text) {
                var spoken = text.split("\n").map(function (l) { return l.replace(DONE, "").trim(); }).filter(Boolean).join("\n");
                if (!spoken) { return Promise.resolve(true); }
                return clean(spoken).then(function (result) {
                    var value = ((result && result.text) || spoken).split("\n").map(capFirst).join("\n");
                    setField(id, value, true);
                    heard("Written:\n" + value);
                    return true;
                });
            }
        };
    }

    function yesNo(group, ask, onYes, onNo) {
        var step = {
            group: group, ask: ask + " Say yes or no.", inserted: 0,
            answer: function (text) {
                var t = text.toLowerCase();
                var yes = /\b(yes|yeah|yep|sure|ok|okay|of course|haan|ha|i do|i have)\b/.test(t);
                var no = /\b(no|nope|nah|not|none|nahi|don'?t|do not|haven'?t)\b/.test(t);
                if (no) { yes = false; }          // "I don't have any" is a no
                if (!yes && !no) {
                    heard("Please say yes or no.");
                    return speak("Please say yes or no.").then(function () { return false; });
                }
                // Answering again after "back": remove the questions added last time
                if (step.inserted) { steps.splice(pos + 1, step.inserted); step.inserted = 0; }
                var added = (yes ? onYes : onNo || function () { return []; })() || [];
                steps.splice.apply(steps, [pos + 1, 0].concat(added));
                step.inserted = added.length;
                heard(yes ? "Yes." : "No.");
                return Promise.resolve(true);
            }
        };
        return step;
    }

    // A step that only speaks, then adds the questions of a section (once, even after "back")
    function insertStep(group, ask, make) {
        var step = {
            group: group, ask: ask, noListen: true, inserted: 0,
            answer: function () {
                if (step.inserted) { steps.splice(pos + 1, step.inserted); }
                var added = make();
                steps.splice.apply(steps, [pos + 1, 0].concat(added));
                step.inserted = added.length;
                return Promise.resolve(true);
            }
        };
        return step;
    }

    function waitFor(box, ms) {
        return new Promise(function (resolve) {
            var start = Date.now();
            (function poll() {
                var state = box.getAttribute("data-state");
                if (!box.hidden && state) { return resolve(state); }
                if (Date.now() - start > ms) { return resolve("timeout"); }
                setTimeout(poll, 300);
            })();
        });
    }

    function choiceStep(group, box) {
        return {
            group: group, ask: "Say \"use it\" to keep this wording, or \"keep mine\" to keep your own words.",
            answer: function (text) {
                var t = text.toLowerCase();
                var buttons = Array.prototype.slice.call(box.querySelectorAll("button"));
                var pick = /\b(mine|my own|original|my words|don'?t|no)\b/.test(t) ? "Keep mine"
                    : /\b(use|yes|okay|ok|keep it|sure|fine|good)\b/.test(t) ? "Use this" : null;
                var button = buttons.filter(function (b) { return b.textContent === pick; })[0];
                if (!pick || !button) {
                    return speak("Please say use it, or keep mine.").then(function () { return false; });
                }
                button.click();
                heard(pick === "Use this" ? "Using the suggested wording." : "Keeping your own words.");
                return Promise.resolve(true);
            }
        };
    }

    // Ask the AI to polish what was said (same button and checks as clicking "Help me write this")
    function polishStep(group, assistSelector, targetId, ask) {
        return yesNo(group, ask, function () {
            return [{
                group: group, ask: "Writing it now. One moment.", field: targetId, noListen: true,
                answer: function () {
                    var button = form.querySelector(assistSelector);
                    var box = form.querySelector("[data-assist-for='" + targetId + "']");
                    if (!button || !box) { return Promise.resolve(true); }
                    box.hidden = true;
                    box.removeAttribute("data-state");
                    button.click();
                    return waitFor(box, 45000).then(function (state) {
                        if (state !== "ready") {
                            var message = box.textContent.trim() || "The AI did not answer in time. Your own words are kept.";
                            heard(message);
                            return speak(message).then(function () { return true; });
                        }
                        var suggestion = box.querySelector(".assist-text").textContent;
                        var warnings = box.querySelectorAll("li").length;
                        steps.splice(pos + 1, 0, choiceStep(group, box));
                        return speak("Here is a suggestion. " + suggestion.replace(/\n/g, ". ")
                            + (warnings ? ". Please check the " + warnings + " warning" + (warnings > 1 ? "s" : "") + " below it." : ""))
                            .then(function () { return true; });
                    });
                }
            }];
        });
    }

    function skillsStep() {
        return {
            group: "Skills", ask: "Which skills do you know? Say them one after another, for example: Python, Java, MySQL and Git.",
            field: "skills-0-items",
            answer: function (text) {
                return clean(text, "skills").then(function (result) {
                    var skills = (result && result.skills) || [];
                    var other = (result && result.other) || [];
                    var field = Array.prototype.filter.call(form.querySelectorAll("[name$='-items'][name^='skills-']"),
                        function (f) { return !f.value.trim(); })[0] || form.querySelector("[name='skills-0-items']");
                    if (skills.length) { setField(field.id, skills.join(", "), true); }
                    heard(skills.length ? "Written: " + skills.join(", ") : "I did not recognise any skills.");
                    if (other.length) {
                        steps.splice(pos + 1, 0, yesNo("Skills", "I also heard: " + other.join(", ") + ". Should I add " + (other.length > 1 ? "them as skills" : "it as a skill") + " too?",
                            function () { setField(field.id, other.join(", "), true); return []; }));
                    } else if (!skills.length) {
                        return speak("I did not recognise any skills. Please say them again.").then(function () { return false; });
                    }
                    return true;
                });
            }
        };
    }

    // -----------------------------------------
    // The interview
    // -----------------------------------------

    function educationSteps() {
        var i = emptyEntry("education", "Education");
        if (i < 0) { return []; }
        var p = "education-" + i + "-";
        return [
            textStep("Education", p + "degree", "Which degree or class? For example: B Tech in Computer Science, or Class 12."),
            textStep("Education", p + "school", "Which college or school?", { title: true }),
            datesStep("Education", p + "start", p + "end", "Which years? For example: 2023 to 2027."),
            textStep("Education", p + "score", "Your CGPA or percentage? Say skip to leave it out.", { optional: true }),
            yesNo("Education", "Do you want to add another one, like class 12?", educationSteps),
        ];
    }

    function projectSteps() {
        var i = emptyEntry("projects", "Project");
        if (i < 0) { return []; }
        var p = "projects-" + i + "-";
        return [
            textStep("Projects", p + "title", "What is the project called?", { title: true }),
            toolsStep("Projects", p + "tech", "Which tools or languages did you use?"),
            longStep("Projects", p + "bullets", "What did you build, and what did you do in it? Speak in detail and pause between points. Say done when you have finished."),
            polishStep("Projects", "[data-assist=bullets][data-section=projects][data-index='" + i + "']", p + "bullets",
                "Should the AI turn this into resume bullet points? It will only use what you said."),
            yesNo("Projects", "Do you have another project?", projectSteps),
        ];
    }

    function experienceSteps() {
        var i = emptyEntry("experience", "Experience");
        if (i < 0) { return []; }
        var p = "experience-" + i + "-";
        return [
            textStep("Experience", p + "title", "What was your role? For example: Backend Intern.", { title: true }),
            textStep("Experience", p + "org", "Which company or organisation?", { title: true }),
            datesStep("Experience", p + "start", p + "end", "From when to when? For example: June 2025 to August 2025."),
            longStep("Experience", p + "bullets", "What did you do there? Speak in detail and pause between points. Say done when you have finished."),
            polishStep("Experience", "[data-assist=bullets][data-section=experience][data-index='" + i + "']", p + "bullets",
                "Should the AI turn this into resume bullet points? It will only use what you said."),
            yesNo("Experience", "Do you have another internship or job?", experienceSteps),
        ];
    }

    function certificateSteps() {
        var i = emptyEntry("certifications", "Certificate");
        if (i < 0) { return []; }
        var p = "certifications-" + i + "-";
        return [
            textStep("Certificates", p + "name", "What is the certificate called?"),
            textStep("Certificates", p + "issuer", "Who gave it? Say skip if you are not sure.", { optional: true, title: true }),
            textStep("Certificates", p + "date", "When did you get it? For example: November 2026.", { optional: true }),
            yesNo("Certificates", "Do you have another certificate?", certificateSteps),
        ];
    }

    function plan() {
        var about = "About you";
        return [
            textStep(about, "name", "Let's start. What is your full name?", { title: true, skipIfFilled: true }),
            textStep(about, "headline", "In one line, what are you? For example: Computer Science student. Say skip to leave it out.", { optional: true, skipIfFilled: true }),
            emailStep(about, "email"),
            phoneStep(about, "phone"),
            textStep(about, "location", "Which city do you live in? Say skip to leave it out.", { optional: true, skipIfFilled: true, title: true }),
            insertStep("Education", "Now your education.", educationSteps),
            skillsStep(),
            yesNo("Projects", "Do you have a project to add? College and personal projects count.", projectSteps),
            yesNo("Experience", "Do you have any internship or work experience?", experienceSteps),
            yesNo("Certificates", "Do you have any certificates?", certificateSteps),
            yesNo("Achievements", "Any achievements, awards or positions, like a hackathon prize or club role?", function () {
                return [longStep("Achievements", "achievements-text", "Tell me your achievements, one at a time, pausing between them. Say done when you have finished.")];
            }),
            polishStep("Summary", "[data-assist=summary]", "summary",
                "Last step: should the AI write a short summary for the top of your resume, using only what you told me?"),
        ];
    }

    // -----------------------------------------
    // Run
    // -----------------------------------------

    function pause(message) {
        running = false;
        if (recognition) { recognition.abort(); }
        if (window.speechSynthesis) { window.speechSynthesis.cancel(); }
        setState(message, false);
        startButton.innerHTML = '<i class="fa-solid fa-microphone" aria-hidden="true"></i> Continue by voice';
        startButton.hidden = false;
        panel.classList.remove("voice-running");
    }

    function handle(cmd) {
        if (cmd === "skip") { heard("Skipped."); pos += 1; }
        else if (cmd === "back") { heard("Going back."); pos = Math.max(0, pos - 1); while (pos > 0 && steps[pos].noListen) { pos -= 1; } }
        else if (cmd === "stop") { pause("Paused. Press Continue by voice when you are ready."); }
    }

    function run() {

        if (!running) { return; }

        // Questions already answered in the form are skipped the first time (not after "back")
        while (pos < steps.length && steps[pos].skipIf && !steps[pos].visited && steps[pos].skipIf()) { steps[pos].visited = true; pos += 1; }

        if (pos >= steps.length) {
            running = false;
            panel.classList.remove("voice-running");
            if (highlighted) { highlighted.classList.remove("voice-target"); }
            var message = "All done! Check the preview, correct anything by typing, then press Save to My Resumes.";
            $("[data-voice-question]").textContent = message;
            setState("Finished.", false);
            startButton.innerHTML = '<i class="fa-solid fa-microphone" aria-hidden="true"></i> Start again';
            startButton.hidden = false;
            steps = [];
            speak(message);
            return;
        }

        var step = steps[pos];
        step.visited = true;
        command = null;
        show(step);

        speak(step.ask).then(function () {
            if (!running) { return null; }
            if (command) { return { command: command }; }
            if (step.noListen) { return { text: "" }; }
            return listen(step.long).then(function (result) {
                if (command) { return { command: command }; }
                if (result.error === "not-allowed" || result.error === "service-not-allowed") {
                    return { blocked: true };
                }
                var text = result.finals.join(step.long ? "\n" : " ").trim();
                return { text: text, command: text ? commandOf(text) : null };
            });
        }).then(function (result) {
            if (!running || !result) { return; }
            if (result.blocked) {
                pause("The microphone is blocked. Allow it for this site (the microphone icon in the address bar), then press Continue by voice.");
                return;
            }
            if (result.command) {
                handle(result.command);
                return run();
            }
            if (!step.noListen && !result.text) {
                silences += 1;
                if (silences >= 2) { silences = 0; pause("I did not hear anything. Press Continue by voice when you are ready."); return; }
                heard("I did not hear anything. Let's try again.");
                return run();
            }
            silences = 0;
            setState("Writing...", false);
            return step.answer(result.text).then(function (advance) {
                if (advance !== false) { pos += 1; }
                return run();
            });
        });
    }

    panel.querySelectorAll("[data-voice-cmd]").forEach(function (button) {
        button.addEventListener("click", function () {
            var cmd = button.getAttribute("data-voice-cmd");
            if (cmd === "done") { if (recognition) { recognition.stop(); } return; }
            command = cmd;
            if (cmd === "stop") { pause("Paused. Press Continue by voice when you are ready."); return; }
            if (recognition) { recognition.abort(); }
            if (window.speechSynthesis) { window.speechSynthesis.cancel(); }
        });
    });

    startButton.addEventListener("click", function () {
        if (!steps.length) { steps = plan(); pos = 0; }
        running = true;
        startButton.hidden = true;
        panel.classList.add("voice-running");
        if (!started) {
            started = true;
            speak("I will ask you one question at a time. Answer after each question. You can say skip, back, repeat or stop at any time.")
                .then(run);
        } else {
            run();
        }
    });

    // Opened with ?voice=1 ("Start by voice"): show the panel; the user presses Start (browsers need a click for the microphone)
    if (panel.hasAttribute("data-voice-invite")) {
        panel.scrollIntoView({ block: "start" });
        startButton.focus({ preventScroll: true });
    }

})();
