"use strict";

(() => {
  const workspace = document.getElementById("workspace");
  const io = {input: "Input", output: "Output", shuffle_read: "Shuffle Read", shuffle_write: "Shuffle Write"};
  const jobGroups = {RUNNING: "Active", SUCCEEDED: "Completed", FAILED: "Failed"};
  const stageGroups = {ACTIVE: "Active", PENDING: "Pending", COMPLETE: "Completed", SKIPPED: "Skipped", FAILED: "Failed"};
  const queryGroups = {RUNNING: "Running", COMPLETED: "Completed", FAILED: "Failed"};

  function add(parent, tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  function duration(ms, detailed = false) {
    if (ms == null) return "Unknown";
    if (ms < 100) return `${ms.toFixed(detailed ? 1 : 0)} ms`;
    if (ms < 60000) return `${(ms / 1000).toFixed(ms < 1000 ? 1 : 0)} s`;
    if (ms < 3600000) return `${(ms / 60000).toFixed(ms < 600000 ? 1 : 0)} min`;
    return `${(ms / 3600000).toFixed(1)} h`;
  }

  // The server-rendered stage table keeps trailing zeroes. DataTables drops them.
  function bytes(value, fixed = false) {
    if (!value) return "0.0 B";
    const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB"];
    const unit = Math.min(units.length - 1, Math.floor(Math.log2(value) / 10));
    const amount = (value / 1024 ** unit).toFixed(1);
    return `${fixed ? amount : Number(amount)} ${units[unit]}`;
  }

  const submitted = row => row.submitted ? row.submitted.replaceAll("-", "/") : "Unknown";
  const sum = (rows, key) => rows.reduce((total, row) => total + row[key], 0);
  const link = (parent, text) => add(parent, "span", "link", text);
  const toggle = (parent, text, open, tag = "div") => add(parent, tag, open ? "toggle open" : "toggle", text);
  const charts = window.sparkCharts(add);

  function navbar({app, view, queries, query}) {
    const nav = add(workspace, "nav", "navbar");
    const brand = add(nav, "div", "brand");
    brand.append(document.getElementById("brand").content.cloneNode(true));
    add(brand, "span", "version", app.version);
    const tabs = add(nav, "div", "tabs");
    const names = {jobs: "Jobs", stages: "Stages", storage: "Storage", environment: "Environment", executors: "Executors"};
    if (view === "sql" || query || queries.length) names.sql = "SQL / DataFrame";
    const active = ({job: "jobs", stage: "stages"})[view] || view;
    for (const [id, title] of Object.entries(names)) {
      add(tabs, "span", id === active ? "tab active" : "tab", title);
    }
    const name = add(nav, "div", "app-name");
    add(name, "strong", "", app.name.length < 36 ? app.name : `${app.name.slice(0, 32)}...`);
    add(name, "span", "", " application UI");
  }

  function summary(parent, entries) {
    const list = add(parent, "ul", "summary");
    for (const [label, value, linked] of entries) {
      if (value == null || value === "") continue;
      const item = add(list, "li");
      add(item, "strong", linked ? "link" : "", `${label}: `);
      if (Array.isArray(value)) link(item, value.join(" "));
      else add(item, "span", "", value);
    }
    if (!list.childElementCount) list.remove();
  }

  function pager(parent, count, tasks = false) {
    const bar = add(parent, "div", "pager");
    if (!tasks) {
      const page = add(bar, "span", "", "Page: ");
      add(page, "span", "page-number", "1");
    }
    const form = add(bar, "div", "pages");
    add(form, "span", "", `${tasks ? `Tasks: ${count}. ` : ""}1 Pages. Jump to`);
    add(form, "span", "field", "1");
    add(form, "span", "", ". Show");
    add(form, "span", "field", tasks ? count : Math.max(100, count));
    add(form, "span", "", "items in a page.");
    add(form, "span", "go", "Go");
  }

  function tools(parent, count, footer) {
    const bar = add(parent, "div", footer ? "tools footer" : "tools");
    if (footer) {
      add(bar, "span", "", `Showing ${count ? 1 : 0} to ${count} of ${count} entries`);
      const pages = link(bar, "Previous");
      add(pages, "span", "current", "1");
      pages.append("Next");
    } else {
      const show = add(bar, "span", "", "Show ");
      add(show, "span", "field choice", [20, 40, 60, 100].find(n => n >= count) || count);
      show.append(" entries");
      add(add(bar, "span", "", "Search: "), "span", "field");
    }
  }

  function table(parent, kind, headers, rows, cells, options = {}) {
    const {compact, controls, sort, minWidth, columns} = options;
    if (controls) tools(parent, rows.length, false);
    const grid = add(parent, "table", `${kind}-table${compact ? " compact" : ""}`);
    const heading = add(add(grid, "thead"), "tr");
    headers.forEach((label, i) => {
      const th = add(heading, "th", !i && sort ? "sorted" : "", label);
      if (!i && sort === "desc") th.append(" ▼");
    });
    const body = add(grid, "tbody");
    for (const row of rows) {
      const tr = add(body, "tr", `${kind.replace(/s$/, "")}-row`);
      if (row.id != null) tr.dataset.id = row.id;
      if (row.attempt != null) tr.dataset.attempt = row.attempt;
      cells(row).forEach((value, i) => {
        const td = add(tr, "td");
        td.dataset.label = headers[i];
        if (typeof value === "function") value(td);
        else if (value != null) td.textContent = value;
      });
    }
    if (!rows.length) add(add(body, "tr"), "td", "empty", "No data available in table").colSpan = headers.length;
    if (minWidth) {
      const width = parent.clientWidth / parseFloat(getComputedStyle(grid).fontSize);
      if (width < minWidth || grid.offsetWidth > parent.clientWidth) {
        grid.classList.add("folded");
        grid.style.setProperty("--columns", Math.min(columns || 5, Math.max(2, Math.floor(width / 9))));
      }
    }
    if (controls) tools(parent, rows.length, true);
    return grid;
  }

  function progress(row) {
    return td => {
      td.className = "progress-cell";
      const box = add(td, "div", "progress");
      const {completed, active, failed, tasks} = row;
      const done = tasks ? Math.min(100, 100 * completed / tasks) : 100;
      const busy = tasks ? Math.min(100 - done, 100 * active / tasks) : 0;
      add(box, "div", "progress-bar progress-completed").style.width = `${done}%`;
      const running = add(box, "div", "progress-bar progress-started");
      running.style.left = `${done}%`;
      running.style.width = `${busy}%`;
      const note = failed ? ` (${failed} failed)` : active ? ` (${active} running)` : "";
      add(box, "span", "", `${completed}/${tasks}${note}`);
    };
  }

  function description(row, kind, lastStage) {
    return td => {
      td.className = "description";
      if (kind === "jobs" && lastStage) add(td, "div", "", row.name);
      link(td, kind === "sql" ? row.description : lastStage?.name || row.name);
      const actions = add(td, "div", "actions");
      if (kind !== "jobs") add(actions, "span", "", "+details");
      if (kind !== "sql" && ["ACTIVE", "RUNNING"].includes(row.status)) add(actions, "span", "", "(kill)");
    };
  }

  function jobsTable(parent, rows, c) {
    const stages = new Map(c.stages.map(stage => [stage.id, stage]));
    const headers = ["Job Id", "Description", "Submitted", "Duration", "Stages: Succeeded/Total", "Tasks (for all stages): Succeeded/Total"];
    table(parent, "jobs", headers, rows, job => {
      const records = job.stage_ids.map(id => stages.get(id)).filter(Boolean);
      const skipped = records.filter(stage => stage.status === "SKIPPED").length;
      const failed = records.filter(stage => stage.status === "FAILED").length;
      const last = records.reduce((latest, stage) => !latest || latest.id < stage.id ? stage : latest, null);
      let counts = `${job.stages_completed}/${job.stage_ids.length - skipped}`;
      if (failed) counts += ` (${failed} failed)`;
      if (skipped) counts += ` (${skipped} skipped)`;
      return [job.id, description(job, "jobs", last), submitted(job), duration(job.duration), counts, progress(job)];
    }, {sort: "desc", minWidth: 43, columns: 4});
  }

  function stagesTable(parent, rows, c, status) {
    const fair = c.app.scheduler === "FAIR";
    const headers = ["Stage Id", ...(fair ? ["Pool Name"] : []), "Description", "Submitted", "Duration", "Tasks: Succeeded/Total", ...Object.values(io)];
    if (status === "FAILED") headers.push("Failure Reason");
    table(parent, "stages", headers, rows, stage => [
      stage.attempt ? `${stage.id} (retry ${stage.attempt})` : stage.id,
      ...(fair ? [""] : []), description(stage, "stages"), submitted(stage),
      !stage.duration && ["PENDING", "SKIPPED"].includes(status) ? "Unknown" : duration(stage.duration), progress(stage),
      ...Object.keys(io).map(key => stage[key] ? bytes(stage[key], true) : ""), ...(status === "FAILED" ? [""] : [])
    ], {sort: "desc", minWidth: fair ? 63 : 58});
  }

  function grouped(parent, c, records, groups, noun, renderTable, extra = [], beforeTables) {
    const sections = Object.entries(groups).map(([status, name]) => ({
      status, title: `${name} ${noun}`,
      rows: records.filter(r => r.status === status).sort((a, b) => b.id - a.id || (b.attempt || 0) - (a.attempt || 0))
    })).filter(section => section.rows.length);
    if (c.frame !== "none") summary(parent, [...extra, ...sections.map(s => [s.title, s.rows.length, true])]);
    if (beforeTables) beforeTables();
    if (!sections.length) renderTable(parent, [], c);
    for (const {status, title, rows} of sections) {
      const group = add(parent, "section", "group");
      toggle(group, `${title} (${rows.length})`, true, "h4");
      if (c.frame !== "none") pager(group, rows.length);
      renderTable(group, rows, c, status);
      if (c.frame !== "none") pager(group, rows.length);
    }
  }

  function timeline(parent, c, rows) {
    if (c.frame !== "none" || c.timeline) toggle(parent, "Event Timeline", c.timeline);
    if (c.timeline) charts.timeline(add(parent, "div", "timeline"), c, rows, pager);
  }

  function dag(parent, c, rows) {
    if (c.frame !== "none" || c.dag) toggle(parent, "DAG Visualization", c.dag);
    if (c.dag) charts.graph(add(parent, "div", "dag"), rows, false);
  }

  function jobs(parent, c) {
    const {user, uptime, scheduler} = c.app;
    grouped(parent, c, c.jobs, jobGroups, "Jobs", jobsTable,
      [["User", user], ["Total Uptime", uptime], ["Scheduling Mode", scheduler]], () => timeline(parent, c, c.jobs));
  }

  function job(parent, c) {
    const job = c.job;
    const ids = new Set(job.stage_ids);
    const rows = c.stages.filter(stage => ids.has(stage.id));
    const query = c.queries.find(q => q.job_ids.includes(job.id));
    const info = [["Status", job.status], ["Submitted", submitted(job)], ["Duration", duration(job.duration)]];
    if (query) info.push(["Associated SQL Query", [query.id]]);
    grouped(parent, c, rows, stageGroups, "Stages", stagesTable, info, () => {
      timeline(parent, c, rows);
      dag(parent, c, rows);
    });
  }

  function metrics(parent, rows, keys) {
    const completed = rows.filter(row => row.status === "SUCCESS");
    const section = add(parent, "section", "metrics");
    const title = add(section, "h4", "", "Summary Metrics");
    if (completed.length) {
      title.append(" for ");
      link(title, `${completed.length} Completed Tasks`);
    }
    const labels = {duration: "Duration", gc_time: "GC Time", ...io};
    const data = completed.length ? ["duration", "gc_time", ...keys] : [];
    table(add(section, "div", "inset"), "metrics", ["Metric", "Min", "25th percentile", "Median", "75th percentile", "Max"], data, key => {
      const sorted = completed.map(row => row[key]).sort((a, b) => a - b);
      // Spark selects observed values by zero-based rank, without interpolation.
      const values = [0, .25, .5, .75, 1].map(q => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))]);
      return [labels[key], ...values.map(value => io[key] ? bytes(value) : duration(value, true))];
    }, {compact: true, minWidth: 25, columns: 3});
  }

  function stage(parent, c) {
    const s = c.stage;
    const rows = [...s.task_rows].sort((a, b) => a.index - b.index || a.attempt - b.attempt);
    const keys = Object.keys(io).filter(key => s[key] || rows.some(row => row[key]));
    if (c.frame !== "none") {
      const entries = [["Locality Level Summary", s.locality]];
      if (rows.length) entries.unshift(["Total Time Across All Tasks", duration(sum(rows, "duration"))]);
      else entries.unshift(["Status", s.status], ["Tasks", s.tasks]);
      for (const key of keys) if (s[key]) entries.push([`${io[key]} Size`, bytes(s[key], true)]);
      if (s.job_ids.length) entries.push(["Associated Job Ids", s.job_ids]);
      summary(parent, entries);
    }
    const byId = new Map(c.stages.map(item => [item.id, item]));
    const ancestors = new Map([[s.id, s]]);
    for (const item of ancestors.values()) {
      for (const id of item.parents) if (byId.has(id) && !ancestors.has(id)) ancestors.set(id, byId.get(id));
    }
    dag(parent, c, [...ancestors.values()]);
    if (c.frame !== "none") toggle(parent, "Show Additional Metrics", false);
    timeline(parent, c, rows);
    metrics(parent, rows, keys);
    if (c.frame !== "none") toggle(parent, "Aggregated Metrics by Executor", false, "h4");
    add(parent, "h4", "", rows.length ? `Tasks (${rows.length})` : "Tasks");
    const headers = ["Index", "Task ID", "Attempt", "Status", "Locality level", "Executor ID", "Host", "Launch Time", "Duration", "GC Time", ...keys.map(key => `${io[key]} Size`), "Errors"];
    table(add(parent, "div", "inset"), "tasks", headers, rows, row => [
      row.index, row.id, row.attempt, row.status, row.locality, row.executor, row.host, row.launch_time || "-",
      duration(row.duration, true), duration(row.gc_time, true), ...keys.map(key => bytes(row[key])), ""
    ], {compact: true, controls: c.frame !== "none", sort: "asc", minWidth: 65 + 4 * keys.length});
  }

  function executorCells(row) {
    const shade = (text, ratio, active = false) => td => {
      td.textContent = text;
      if (ratio > 0) {
        td.style.backgroundColor = `hsla(${active ? 240 : 0}, 100%, 50%, ${Math.min(1, .5 + ratio)})`;
        td.style.color = "white";
      }
    };
    const time = `${duration(row.duration, true)} (${duration(row.gc_time, true)})`;
    return [row.rdd_blocks, td => {
      td.className = "storage";
      td.textContent = `${bytes(row.storage_used)} / ${bytes(row.storage_total)}`;
    }, bytes(row.disk_used), row.cores, shade(row.active, .5 * row.active / (row.cores || 1), true),
    shade(row.failed, 5 * row.failed / (row.tasks || 1)), row.completed, row.tasks,
    shade(time, row.gc_time > .1 * row.duration ? row.gc_time / (row.duration || 1) : 0),
    bytes(row.input), bytes(row.shuffle_read), bytes(row.shuffle_write)];
  }

  function executors(parent, c) {
    const records = [...c.executors].sort((a, b) => {
      const numeric = id => /^\d+$/.test(id);
      return Number(numeric(a.id)) - Number(numeric(b.id)) || String(a.id).localeCompare(String(b.id), "en", {numeric: true});
    });
    const fields = ["rdd_blocks", "storage_used", "storage_total", "disk_used", "cores", "active", "failed", "completed", "tasks", "duration", "gc_time", "input", "shuffle_read", "shuffle_write"];
    const headers = ["RDD Blocks", "Storage Memory", "Disk Used", "Cores", "Active Tasks", "Failed Tasks", "Complete Tasks", "Total Tasks", "Task Time (GC Time)", "Input", "Shuffle Read", "Shuffle Write"];
    const totals = ["Active", "Dead", "Total"].map(status => {
      const rows = status === "Total" ? records : records.filter(item => item.status === status);
      const group = {label: `${status}(${rows.length})`};
      for (const key of fields) group[key] = sum(rows, key);
      return group;
    });
    if (c.frame !== "none") toggle(parent, "Show Additional Metrics", false);
    const section = add(parent, "section", "summary executor-summary");
    add(section, "h4", "", "Summary");
    table(add(section, "div", "inset"), "executor-summary", ["", ...headers], totals,
      row => [row.label, ...executorCells(row)], {compact: true, minWidth: 65});
    add(parent, "h4", "", "Executors");
    table(add(parent, "div", "inset"), "executors", ["Executor ID", "Address", "Status", ...headers, "Add Time"], records, row => [
      row.id, td => { td.className = "address"; td.textContent = row.host; }, row.status, ...executorCells(row),
      td => { td.className = "added"; td.textContent = row.added || "-"; }
    ], {compact: true, sort: "asc", controls: c.frame !== "none", minWidth: 78, columns: 4});
  }

  function sql(parent, c) {
    const jobs = new Map(c.jobs.map(row => [row.id, row.status]));
    const labels = {RUNNING: "Running", SUCCEEDED: "Succeeded", FAILED: "Failed"};
    grouped(parent, c, c.queries, queryGroups, "Queries", (group, rows, config, status) => {
      const known = rows.every(q => q.job_ids.every(id => jobs.has(id)));
      const split = rows.length && known && status !== "COMPLETED";
      const fields = split ? Object.keys(labels).filter(key => status === "RUNNING" || key !== "RUNNING") : [null];
      const headers = ["ID", "Description", "Submitted", "Duration", ...fields.map(key => key ? `${labels[key]} Job IDs` : "Job IDs")];
      table(group, "sql", headers, rows, q => [
        q.id, description(q, "sql"), submitted(q), duration(q.duration),
        ...fields.map(key => td => {
          for (const id of q.job_ids) if (!key || jobs.get(id) === key) link(td, `[${id}]`);
        })
      ], {sort: "desc", minWidth: split ? 49 : 34, columns: 3});
    });
    const q = c.query;
    if (!q) return;
    const plan = add(parent, "section", "sql-plan");
    add(plan, "h3", "", `Details for Query ${q.id}`);
    const info = [["Submitted Time", submitted(q)], ["Duration", duration(q.duration)]];
    for (const [status, label] of Object.entries(labels)) {
      const ids = q.job_ids.filter(id => jobs.get(id) === status);
      if (ids.length) info.push([`${label} Jobs`, ids]);
    }
    const unknown = q.job_ids.filter(id => !jobs.has(id));
    if (unknown.length) info.push(["Job IDs", unknown]);
    summary(plan, info);
    charts.graph(add(plan, "div", "operators"), q.plan, true);
    if (c.frame !== "none") toggle(plan, "Details", false);
  }

  window.renderSpark = async config => {
    const c = {jobs: [], stages: [], executors: [], queries: [], frame: "workspace", ...config};
    const font = await window.sessionFont(c.font, '-apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif', "Spark");
    workspace.replaceChildren();
    workspace.className = c.frame;
    workspace.style.width = `${c.width}px`;
    workspace.style.fontSize = `${c.fontSize || 14}px`;
    workspace.style.fontFamily = font;
    workspace.style.setProperty("--gap", `${c.lineGap || 0}px`);
    const titles = {
      jobs: "Spark Jobs", job: `Details for Job ${c.job?.id}`, stages: "Stages for All Jobs",
      stage: `Details for Stage ${c.stage?.id} (Attempt ${c.stage?.attempt})`, executors: "Executors", sql: "SQL / DataFrame"
    };
    if (c.frame === "workspace") navbar(c);
    const content = add(workspace, "div", "content");
    if (c.frame !== "none") {
      const title = add(content, "h3", "page-title", titles[c.view]);
      if (c.view === "jobs") {
        const help = add(title, "sup", "", " (");
        link(help, "?");
        help.append(")");
      }
    }
    const stages = () => grouped(content, c, c.stages, stageGroups, "Stages", stagesTable);
    ({jobs, job, stages, stage, executors, sql})[c.view](content, c);
    await document.fonts.ready;
    return [];
  };
})();
