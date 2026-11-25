/* attach.js: files, several at once or a whole folder, read into the survey's description.
 *
 * Each file goes to /intake/read-file, which judges who wrote it (attachments.py). A file
 * the founder wrote comes back as its own sentences, copied word for word; they are added
 * to the description box as a labelled block the founder can read, edit or take out. A
 * file someone else wrote comes back as its figures only, kept apart as sources, so a
 * market report's numbers never become "you said". The founder can overrule the judgement
 * with "Written by me". Added 2026-11-23; before it the survey took one .txt or .md file.
 */
(function () {
  "use strict";

  // file_text.ACCEPTED, kept in step by test_attaching_files.py.
  var ACCEPT = [".csv", ".docx", ".eml", ".gif", ".heic", ".heif", ".htm", ".html", ".jpeg",
    ".jpg", ".markdown", ".md", ".odp", ".ods", ".odt", ".pdf", ".png", ".pptx", ".text",
    ".tsv", ".txt", ".webp", ".xlsx", ".zip"];
  var MAX_FILES = 20, MAX_FILE = 15 * 1024 * 1024, MAX_TOTAL = 25 * 1024 * 1024;
  var PARALLEL = 3;
  // Mac resource forks and hidden files, wherever they sit in a folder.
  var SKIP = /(^|\/)(__MACOSX(\/|$)|\.)/i;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function suffix(name) {
    var m = /\.[A-Za-z0-9]{1,9}$/.exec(name || "");
    return m ? m[0].toLowerCase() : "";
  }

  /* The block a founder's file adds to the description: its name, then its sentences. */
  function block(f) {
    return "From your file " + f.name + ":\n" + f.passages.join("\n");
  }

  function mount(opts) {
    var ta = opts.textarea, tools = opts.tools, host = opts.list, report = opts.error;
    var files = opts.restore || [];
    var used = 0;

    function changed() { if (opts.onChange) opts.onChange(files); paint(); }

    function addBlock(f) {
      if (!f.passages || !f.passages.length || ta.value.indexOf(block(f)) !== -1) return;
      ta.value = (ta.value.trim() ? ta.value.replace(/\s+$/, "") + "\n\n" : "") + block(f);
      ta.dispatchEvent(new Event("input"));
    }

    function dropBlock(f) {
      var b = block(f);
      if (ta.value.indexOf(b) === -1) return;
      ta.value = ta.value.replace(b, "").replace(/\n{3,}/g, "\n\n").trim();
      ta.dispatchEvent(new Event("input"));
    }

    function setMine(f, mine) {
      f.mine = mine;
      if (mine) addBlock(f); else dropBlock(f);
      changed();
    }

    function status(f) {
      if (f.status === "reading") return "Reading…";
      if (f.status !== "read") return f.problem || "Could not be read.";
      if (f.mine && f.passages.length) {
        var one = f.passages.length === 1;
        return "Added to your description: " + f.passages.length +
          (one ? " passage. Edit it" : " passages. Edit them") + " in the box above.";
      }
      var figs = f.figures.length;
      var what = f.author === "unclear" ? "We could not tell who wrote this. "
                                        : "Looks like someone else's document. ";
      return what + (figs ? "Kept apart as a source with " + figs +
        (figs === 1 ? " figure" : " figures") + "; none are used as your own." :
        "Nothing from it is used as your own words.");
    }

    function paint() {
      host.textContent = "";
      host.hidden = !files.length;
      files.forEach(function (f) {
        var row = el("li", "att " + (f.status === "read" ? (f.mine ? "mine" : "source")
                                                          : f.status));
        var head = el("div", "att-head");
        head.appendChild(el("span", "att-name", f.name));
        var rm = el("button", "att-rm", "×");
        rm.type = "button";
        rm.setAttribute("aria-label", "Remove " + f.name);
        rm.onclick = function () {
          dropBlock(f);
          files = files.filter(function (x) { return x !== f; });
          changed();
        };
        head.appendChild(rm);
        row.appendChild(head);
        row.appendChild(el("div", "att-status", status(f)));
        // A read that failed on the way (a busy model, a dropped upload) can be asked
        // again without finding the file a second time. Restored drafts hold no file.
        if (f.status === "unreadable" && f._file instanceof File) {
          var again = el("button", "att-again", "Try again");
          again.type = "button";
          again.onclick = function () {
            f.status = "reading";
            changed();
            upload(f, f._file);
          };
          row.appendChild(again);
        }
        if (f.status === "read" && f.passages.length) {
          var lab = el("label", "att-mine");
          var box = document.createElement("input");
          box.type = "checkbox";
          box.checked = !!f.mine;
          box.onchange = function () { setMine(f, box.checked); };
          lab.appendChild(box);
          lab.appendChild(document.createTextNode(" Written by me"));
          row.appendChild(lab);
        }
        host.appendChild(row);
      });
    }

    async function upload(f, file) {
      try {
        var r = await fetch("/intake/read-file", {
          method: "POST", body: file,
          headers: { "Content-Type": "application/octet-stream",
                     "X-File-Name": encodeURIComponent(f.name) }
        });
        var body = {};
        try { body = await r.json(); } catch (_) { /* not JSON */ }
        if (!r.ok) {
          Object.assign(f, { status: "unreadable",
                             problem: (body && body.detail) || "Could not be read." });
          return changed();
        }
        var found = (body.files || []);
        var at = files.indexOf(f);
        var made = found.map(function (x) {
          // A file the server could not read keeps its bytes for Try again; a zip's
          // entries do not, since only the whole zip can be sent again.
          var keep = x.status === "unreadable" && found.length === 1 ? { _file: file } : {};
          return Object.assign({}, x, keep,
                               { mine: x.author === "founder" && x.passages.length > 0 });
        });
        if (at === -1) return;               // removed while it was being read
        files.splice.apply(files, [at, 1].concat(made));
        made.forEach(function (x) { if (x.mine) addBlock(x); });
        changed();
      } catch (e) {
        Object.assign(f, { status: "unreadable",
                           problem: "The upload did not reach the server. Try again." });
        changed();
      }
    }

    async function take(list) {
      report.textContent = "";
      var queue = [];
      list.forEach(function (file) {
        var name = file.relativePath || file.webkitRelativePath || file.name;
        if (SKIP.test(name)) return;
        if (ACCEPT.indexOf(suffix(name)) === -1) {
          files.push({ name: name, status: "unreadable", problem: "This kind of file cannot be read yet." });
          return;
        }
        if (files.length >= MAX_FILES) { report.textContent = "Up to " + MAX_FILES + " files."; return; }
        if (file.size > MAX_FILE) {
          files.push({ name: name, status: "unreadable", problem: "Larger than 15 MB." });
          return;
        }
        if (used + file.size > MAX_TOTAL) { report.textContent = "Up to 25 MB of files in all."; return; }
        used += file.size;
        var f = { name: name, status: "reading", passages: [], figures: [], _file: file };
        files.push(f);
        queue.push([f, file]);
      });
      changed();
      var workers = [];
      for (var i = 0; i < PARALLEL; i++) {
        workers.push((async function () {
          while (queue.length) { var job = queue.shift(); await upload(job[0], job[1]); }
        })());
      }
      await Promise.all(workers);
    }

    /* A folder dropped onto the box arrives as entries to walk, not as files. */
    function walk(entry, path) {
      return new Promise(function (resolve) {
        if (entry.isFile) {
          entry.file(function (file) { file.relativePath = path + file.name; resolve([file]); },
                     function () { resolve([]); });
          return;
        }
        if (!entry.isDirectory) return resolve([]);
        var reader = entry.createReader(), all = [];
        (function more() {
          reader.readEntries(async function (batch) {
            if (!batch.length) {
              var nested = await Promise.all(all.map(function (e) {
                return walk(e, path + entry.name + "/");
              }));
              return resolve([].concat.apply([], nested));
            }
            all = all.concat(batch);
            more();
          }, function () { resolve([]); });
        })();
      });
    }

    function picker(label, folder) {
      var b = el("button", "ghost", label);
      b.type = "button";
      var input = document.createElement("input");
      input.type = "file";
      input.multiple = true;
      input.style.display = "none";
      if (folder) input.webkitdirectory = true; else input.accept = ACCEPT.join(",");
      input.onchange = function () { take([].slice.call(input.files)); input.value = ""; };
      b.onclick = function () { input.click(); };
      tools.appendChild(b);
      tools.appendChild(input);
    }

    picker("Attach files", false);
    // A folder picker exists on desktop browsers; a phone picks several files instead.
    if ("webkitdirectory" in document.createElement("input") &&
        !/iPhone|iPad|Android/i.test(navigator.userAgent)) {
      picker("Attach a folder", true);
    }

    ["dragover", "dragenter"].forEach(function (ev) {
      ta.addEventListener(ev, function (e) { e.preventDefault(); ta.classList.add("drop"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
      ta.addEventListener(ev, function () { ta.classList.remove("drop"); });
    });
    ta.addEventListener("drop", async function (e) {
      e.preventDefault();
      var items = e.dataTransfer && e.dataTransfer.items;
      var entries = items ? [].slice.call(items).map(function (i) {
        return i.webkitGetAsEntry ? i.webkitGetAsEntry() : null;
      }).filter(Boolean) : [];
      if (entries.length) {
        var nested = await Promise.all(entries.map(function (x) { return walk(x, ""); }));
        return take([].concat.apply([], nested));
      }
      take([].slice.call((e.dataTransfer && e.dataTransfer.files) || []));
    });

    paint();
    return {
      files: function () { return files; },
      /* What /intake/start keeps as sources: files not used as the founder's words. */
      sources: function () {
        return files.filter(function (f) { return f.status === "read" && !f.mine &&
                                                   f.figures.length; })
          .map(function (f) { return { name: f.name, figures: f.figures }; });
      },
      busy: function () { return files.some(function (f) { return f.status === "reading"; }); }
    };
  }

  window.castorAttach = { mount: mount, ACCEPT: ACCEPT };
})();
