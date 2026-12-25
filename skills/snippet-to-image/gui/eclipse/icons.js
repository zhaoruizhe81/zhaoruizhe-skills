"use strict";

(() => {
  // Workbench icons use a 20 px cell. Share the paint servers across tree rows.
  const ramps = {
    paper: ["#fff", "#f4fcff", "#e4ecf6"],
    edge: ["#bf9b41", "#d7ca91", "#918e71"],
    glass: ["#f8ffff", "#d5effe", "#9fbee4"],
    bar: ["#347bb4", "#afd8ff", "#4782bd"],
    steel: ["#bac6d8", "#f4fcff", "#7289ab"],
    blue: ["#caedff", "#81bdea", "#368ecc", "#32bfdf"],
    green: ["#b3dc7e", "#5ca65e", "#318749", "#479854"],
    purple: ["#d3d0f2", "#9d93cd", "#6462a1", "#53467d"],
    teal: ["#def9f4", "#7fb8ac", "#a8ca5a"],
    red: ["#ffa08c", "#eb6261", "#c9232b"],
    gray: ["#f0f0f0", "#c2c2c2", "#999"],
    amber: ["#fff9cd", "#ffeaaa", "#f4bd57"],
    graphite: ["#b2b2b2", "#919191", "#666"],
    parcel: ["#f5ddae", "#e4c08e", "#bb8762"],
    olive: ["#f7f6d3", "#e0dfae", "#adaf8b"],
    folder: ["#fff2cd", "#ffe4a1", "#e4b66f"],
    project: ["#dde8ff", "#bbdcfe", "#94b4ed"],
    lilac: ["#fff", "#d8d7ea", "#b1add1"],
  };

  function svg(tag, attrs, ...children) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    el.append(...children.flat(Infinity));
    return el;
  }

  function installPaints() {
    if (document.getElementById("eclipse-paints")) return;
    const defs = svg("defs", {id: "eclipse-paints"});
    for (const [name, colors] of Object.entries(ramps)) {
      const stops = colors.map((color, i) => svg("stop", {
        offset: i / (colors.length - 1), "stop-color": color,
      }));
      defs.append(svg("linearGradient", {id: `ec-${name}`, x2: 0, y2: 1}, stops));
    }
    document.body.append(svg("svg", {width: 0, height: 0, "aria-hidden": true,
      style: "position:absolute;pointer-events:none"}, defs));
  }

  const paint = color => Object.hasOwn(ramps, color) ? `url(#ec-${color})` : color;
  const path = (d, fill, stroke = "none", width = 1) =>
    svg("path", {d, fill: paint(fill), stroke: paint(stroke), "stroke-width": width});
  const line = (d, stroke, width) => path(d, "none", stroke, width);
  const box = (x, y, width, height, fill, stroke = "none", rx = 0) =>
    svg("rect", {x, y, width, height, rx, fill: paint(fill), stroke: paint(stroke)});
  const dot = (cx, cy, r, fill, stroke = "none") =>
    svg("circle", {cx, cy, r, fill: paint(fill), stroke: paint(stroke)});
  const group = (transform, ...children) => svg("g", {transform}, ...children);
  const inset = (x, y, scale, ...children) => group(`translate(${x} ${y}) scale(${scale})`, ...children);

  function parcel(olive = false) {
    const fill = olive ? "olive" : "parcel";
    return [box(3.5, 3.5, 13, 13, fill, olive ? "#979871" : "#b48166"),
      box(4, 4, 12, 5, fill), box(4, 10, 12, 6, fill),
      line("M9.6 2v16M2 9.6h16", olive ? "#68683d" : "#78452f", 1.4),
      line("M4.5 4.5h3M11.5 4.5h3M4.5 11.5h3M11.5 11.5h3", "#fff2cc")];
  }

  function folder(contents = [], project = false) {
    const edge = project ? "#535c9d" : "#b57e3f";
    return [path("M1.5 16V6.5h2l1-3h6l2 3H17V16Z", "folder", edge),
      line("M4.5 6h6", "#fff6d5", 1.5), contents,
      path("M1.5 16.5 7 10.4h12v1.8l-5 5H3Z", project ? "project" : "folder", edge),
      line("M7.5 11.5H18", project ? "#eaf4ff" : "#fff1c1")];
  }

  const sheet = () => [path("M3.5 1.5h9l4 4v12.8h-13Z", "paper", "edge", 1.3),
    path("M12.5 2v3.5H16", "#f4dfa2", "#c8ad6a")];
  const note = () => [path("M1.5 1.5h10l4 4v12h-14Z", "paper", "edge"),
    path("M11.5 2v3.5H15", "#f6e2a6", "#c6b470"),
    line("M4 5h5M4 8h8M4 11h6M4 14h5", "#7286af", 1.4)];
  const javaJ = () => line("M12 5.5v6c0 2-1.2 3.1-4.2 3", "#467da9", 2.4);
  const star = () => [path("M14.5 1 16 4l3 1.5L16 7l-1.5 3L13 7l-3-1.5L13 4Z", "amber", "#a67c12", 1.5),
    line("M14.5 2.5v6M11.5 5.5h6", "#fff")];
  const green = (x, y, radius) => dot(x, y, radius, "green", "#126735");
  const classC = () => [green(9, 9, 7.5), line("M12 6a4.25 4.25 0 1 0 0 6", "#fff", 2.2)];
  const staticS = () => line("M18.5 3C18 0 13.5 1 14.5 4c.6 1.5 4 1.2 4 3.6s-4 3-4.5.4", "#d90c39", 1.25);
  const finalF = () => line("M14.5 9.5v-8H19M14.5 5.5H18", "#276196", 1.3);

  const icons = {
    packageExplorer: () => [line("M5.5 2v16M5.5 6.5H12M5.5 14H12", "#777d89", 1.3),
      inset(9, 2, .45, parcel()), inset(9, 9.5, .45, parcel())],
    outline: () => [box(1.5, 1.5, 6.5, 6.5, "glass", "#2583c4"),
      box(1.5, 12.5, 6.5, 6.5, "glass", "#2583c4"), box(10.5, 9, 3, 3, "glass", "#2583c4"),
      line("M11 5h7M16 10.5h2M11 16h7", "#407da8", 1.8)],
    tasks: () => [path("M3.5 1.5h13v16q-3-2-6 .2t-7-.2Z", "lilac", "#626172"),
      line("M6 6h8M6 9h8M6 12h8", "#777584", 1.5)],
    problems: () => [path("M1.5 1.5h14q5 2 2 9t1 8h-17Z", "glass", "#81899f"),
      line("M13.5 2v16M2 10.5h15", "#b0bdd4"), dot(8, 6, 2.7, "red", "#b02d32"),
      path("M5 17.5 8 12l3 5.5Z", "amber", "#d77e23")],
    javadoc: () => svg("text", {x: 3, y: 15, fill: "#12649c", "font-family": "Arial, sans-serif",
      "font-size": 14, "font-weight": "bold", "font-style": "italic"}, "@"),
    declaration: () => [sheet(), line("M9.5 5 7 9l2.5 4M10 8h4M10 11h4", "#5181a9", 1.4),
      path("M10 14h5v-2.5l4 4-4 4V17h-5Z", "amber", "#ad7421", 1.2)],
    console: () => [box(1.5, 3.5, 17, 14, "paper", "edge", .5), box(1.5, 3.5, 17, 4, "bar"),
      inset(1, 4, .75, javaJ())],
    java: () => [sheet(), javaJ()],
    file: sheet,
    project: () => [folder([], true), inset(9, -4, .83, javaJ())],
    library: () => [box(1.5, 13.5, 12, 4, "parcel", "#af5c29"),
      box(2, 10, 10.5, 3, "#409562", "#30824d"), box(1.5, 7, 8.5, 2.5, "bar", "#23628a"),
      path("M12 5.5 14.5 5l4.5 12-2.5.5Z", "folder", "#c68031")],
    folder: () => folder(),
    source: () => folder(inset(7, .5, .64, parcel())),
    package: () => parcel(),
    outlinePackage: () => parcel(true),
    class: classC,
    mainClass: () => [classC(), path("M13 13.5 19 16l-6 3Z", "green", "#156739")],
    interface: () => [dot(9, 9, 7.5, "purple", "#564788"),
      line("M7 5h4M9 5v8M7 13h4", "#fff", 1.9)],
    enum: () => [dot(9, 9, 7.5, "blue", "#236b98"),
      line("M12 5H6.5v8H12M7 9h4", "#fff", 1.8)],
    field: () => dot(5.5, 12.5, 4.5, "blue", "#3074aa"),
    method: () => green(5.5, 12.5, 4.5),
    private: () => box(3.5, 9.5, 5, 5, "#fff5f5", "#df1828"),
    static: staticS,
    final: finalF,
    staticFinal: () => [inset(-7, 0, 1, staticS()), finalF()],
    maven: () => path("M1 15 4 5h3l-.4 1.5Q10 3 12 6.6c2.8-2.7 7.5-2.3 6.5 1.5l-2 7h-3l1.8-6.4c.6-2-2.7-1.8-3.4.4L10 15H7l1.8-6.2c.6-2.2-2.7-2-3.5.7L3.8 15Z", "#365c97"),
    lightbulb: () => [path("M6.8 13c0-2.8-3-3.4-3-7a6.2 6.2 0 0 1 12.4 0c0 3.6-3 4.2-3 7Z", "amber", "#eac25d"),
      path("M6.5 9h7L12 13H8Z", "#fffdeb"), box(7, 13, 6, 4.5, "steel", "#8292a5"), box(9, 18, 2, 1.5, "#556880")],
    minimize: () => box(4.5, 4.5, 11, 4, "none", "#000"),
    maximize: () => [box(4.5, 4.5, 11, 11, "none", "#000"), line("M5 6.5h10", "#000")],
    close: () => line("M5 5 15 15M15 5 5 15", "#000"),
  };

  const windowFrame = () => [box(1.5, 4.5, 16, 13, "paper", "edge"),
    box(1.5, 4.5, 16, 3.5, "bar"), path("M2 8h15v1H2Z", "#afdbf6")];
  const disk = () => [path("M1.5 1.5h15l2 2v15h-17Z", "#b9c9de", "#4c6e9a"),
    box(5.5, 2, 9, 8, "paper", "#5a7692"), line("M7 5h5M7 7h5", "#c7cfd8"),
    box(5.5, 12, 9, 6, "steel", "#233f65"), box(8, 13, 4, 5, "#fff")];
  const undo = () => path("M1 10.5 9 3v5q8 1 8-6c5 9-1 13-8 13v4Z", "paper", "#425878", 1.2);
  const play = () => [green(10, 10.5, 9), path("M7.5 4 15 10.5 7.5 17Z", "#fff")];
  const monitor = () => [box(1.5, 1.5, 16, 13, "bar", "#235391", 1),
    box(3.5, 3.5, 12, 9, "paper", "#3f74b6"), line("M6 7h5M6 10h7", "#5271a3", 1.4),
    path("M7 14h5v2h4v1.5H3V16h4Z", "#3e6b9d")];
  const arrow = () => path("M1 10 8.5 2.8v4H18v6.4H8.5v4Z", "amber", "#a36e18", 1.3);
  const flip = (...children) => group("translate(20 0) scale(-1 1)", ...children);
  const history = () => [flip(arrow()), inset(10, 1, .52, star())];
  const slash = () => line("M1 1.5 18.5 19", "#001d72", 1.65);
  const pin = () => [windowFrame(), line("M10 10 14 14", "#b8cacb", 1.4), line("M10 11 16 5", "#3f4d52", 1.6),
    path("M11 6 14 5l1-3 4 4-3 1-1 3Z", "green", "#148447", 1.5)];
  const pageArrow = () => [line("M8 4h9M8 8h9M8 12h9M8 16h9M18 3v16", "#a3aec2", 1.3),
    box(1.5, 16, 4, 3, "bar"), path("M4 1.5h5v7h3L6.5 15 1 8.5h3Z", "amber", "#b87514", 1.2)];

  Object.assign(icons, {
    new: () => [windowFrame(), line("M8 17q8-1 9-11", "#ffedaa", 1.4), star()],
    save: disk,
    saveAll: () => [inset(0, 0, .8, disk()), inset(3, 2, .85, disk()), inset(6, 6, .7, disk())],
    undo,
    redo: () => flip(undo()),
    run: play,
    coverage: () => [inset(-.5, -.6, .72, play()), box(7, 12, 12, 5, "#cf1617", "#111"), box(7.6, 12.5, 5, 4, "#139900")],
    external: () => [inset(0, 0, .7, play()), box(11, 11, 6, 4, "none", "#ba1717", 1),
      box(8, 13, 11, 6, "red", "#ae0e10", .7), line("M9 15.5h9", "#e9a49f")],
    newPackage: () => [inset(-1, 1, .97, parcel()), star()],
    newClass: () => [inset(0, 1, 1, classC()), star()],
    openType: () => folder([dot(7, 6, 4.5, "purple", "#62528a"), green(14.5, 8.5, 4)]),
    resource: () => folder([box(7.5, 5.5, 11, 7, "paper", "#8996a9"), box(11, 3, 4, 2, "steel", "#8996a9")]),
    search: () => group("rotate(45 10 10)", box(6, -2, 8, 14, "folder", "#c8974c", 3.8),
      dot(10, 3, 1.5, "#7287a2"), box(4.5, 10, 11, 5, "gray", "#786f6b", 1),
      path("M5.5 15h9l-2 7h-5Z", "#fffdec", "#edc671")),
    monitor,
    skipBreakpoints: () => [dot(10, 10.5, 4, "blue", "#2c6388"), line("M3 4 17 17", "#92999e", 2.2)],
    openDeclaration: () => [box(4, 3, 11, 7, "parcel", "#74778b"), box(1, 5, 12, 7, "glass", "#616788"),
      path("M6 7v13l7-6Z", "#333"), inset(8, .5, .66, classC())],
    mark: () => [line("M1 18h12", "#e4d04c", 1.7), path("M6 17 9 11l5 4-4 3Z", "amber", "#dbb122"),
      path("M9 11 17 1h2v9l-5 6Z", "#b2ad8b", "#a79b75"), line("M11 11 18 3", "#d5d0ae", 1.6)],
    workingSet: () => [dot(6, 6, 4, "purple"), dot(13.5, 8, 4.4, "blue"), green(7, 14, 4.2)],
    wrap: () => [note(), path("M16 5h3v9h-7v3l-5-5 5-5v3h4Z", "amber", "#ab7c26", 1.1)],
    block: () => [box(1.5, 1.5, 16, 17, "paper", "edge"), box(6, 6, 7, 8, "glass", "#5279a7"),
      line("M6 9h7M5 4h9M5 16h9", "#5777a6", 1.5),
      line("M4 3v2m0 2v2m0 2v2m0 2v2M15 3v2m0 2v2m0 2v2m0 2v2", "#7788bb")],
    paragraph: () => path("M15 5H8c-5 0-5 7 0 7v6h2V7h2v11h2V7h1Z", "bar"),
    next: pageArrow,
    previous: () => group("translate(0 20) scale(1 -1)", pageArrow()),
    lastEdit: () => flip(history()),
    nextEdit: history,
    back: arrow,
    forward: () => flip(arrow()),
    pin,
    quickAccess: () => [svg("circle", {cx: 8.5, cy: 8.5, r: 6, fill: "none", stroke: "#777", "stroke-width": 2.6}),
      line("M13 13 18 18", "#777", 3)],
    perspective: () => [windowFrame(), line("M7.5 8v9M2 12.5h15", "#81856c"), star()],
    javaPerspective: () => [inset(1, 0, .64, parcel()), dot(11.5, 15, 4, "purple", "#56497f"),
      green(5.5, 12.5, 4), inset(8, -3, .86, javaJ())],
  });

  const gear = () => [path("M8 1h4l1 2 2 1 2-.3 2 4-2 2v1l2 2-2 3-2-.3-2 1-1 2H8l-1-2-2-1-2 .3-2-3 2-2v-1L1 8l2-4 2 .3 2-1Z", "folder", "#634234", 2),
    dot(10, 10, 3, "#b77e2f", "#603819")];
  const breakpoint = (x, y, r) => dot(x, y, r, "blue", "#286498");
  const step = (d, marks) => [path(d, "amber", "#aa7015", 1.25), line(marks, "#42638b", 2.4)];
  const pause = () => [box(3.5, 4, 5, 13, "amber", "#a78322"), box(11.5, 4, 5, 13, "amber", "#a78322")];

  Object.assign(icons, {
    debug: () => [line("M6 6 5 1M9 7l2-5M13 8l2-1 3 1M15 12h2l2 2M12 15l1 4h2M7 13l-1 3 2 2M6 10l-3 2H1M5 6H1", "#448576", 1.5),
      dot(6.2, 6.6, 2.6, "teal", "#276471"),
      group("rotate(-41 11 11)", svg("ellipse", {cx: 11, cy: 11, rx: 4.5, ry: 6, stroke: "#215e71", fill: paint("teal")}),
        line("M11 9v7", "#629282"), line("M9 8V11", "#d7f4e0", 1.7))],
    debugShell: () => [path("M3.5 2h13v12l-4.5 5H3.5Z", "paper", "edge", 1.2),
      line("M5 1v3M8 1v3M11 1v3M14 1v3", "#65718d", 1.5), javaJ(), path("M12 19v-5h4Z", "green", "#2e7442")],
    projectExplorer: () => [inset(0, 0, .8, note()),
      path("M6.5 17.5v-10h5l2 2h5v8Z", "folder", "#aa6c2f", 1.3), line("M7 10.5h11", "#ffecba")],
    process: () => [line("M2 6Q5 0 11 2M2 3v3h3M18 14q-3 6-9 4m9-1v-3h-3", "#246195", 1.6),
      inset(0, 8, .58, gear()), inset(8, 0, .6, gear())],
    thread: () => [inset(7, 0, .6, gear()), inset(-1, 7, .7, pause())],
    stack: () => [3, 8, 13].map(y => box(2.5, y, 15, 3, "bar")),
    variables: () => line("M3 4q-5 5 0 10M5 6l5 6M5 12l5-6M12 4q5 5 0 10M15 7.5h5M15 10.5h5", "#3180b8", 1.2),
    localVariable: () => [dot(10, 10, 5.1, "gray", "#797981"), line("M9 7v5.5h3", "#fff", 1.35)],
    returnValue: () => [line("M10 8V5H4v9h6v-2", "#777", 2),
      path("M7 9h8V6l3.5 4-3.5 4v-3H7Z", "#151515")],
    breakpoint: () => breakpoint(10, 10, 5.8),
    breakpoints: () => [breakpoint(5.5, 6.5, 3.8), breakpoint(14.5, 13, 3.8)],
    expressions: () => [dot(3, 9, 2.5, "glass", "#2476aa"), dot(12.5, 9, 2.5, "glass", "#2476aa"),
      line("M1 7 6 2q2-1 2 1M11 7l6-5q2 0 2 2M5 7h5m-4 7 3 3m0-3-3 3m6-3h4m-4 3h4", "#217ab7", 1.25)],
    resume: () => [box(1.5, 4, 5.5, 12, "amber", "#9c7a16"), path("M9 4 19 10 9 16Z", "green", "#1e6942", 1.2)],
    suspend: pause,
    terminate: () => [box(3.5, 4.5, 12.5, 12.5, "red", "#ce1c19", 1), box(4.5, 5.5, 10.5, 10.5, "red", "#ffc1bb", .75)],
    disconnect: () => [line("M3 13V4l6 6H7m10-3v9l-6-6h2", "#3775a1", 1.5),
      dot(3.5, 14, 2.7, "blue", "#265982"), dot(16, 5, 2.7, "blue", "#265982")],
    stepInto: () => step("M1.5 4H11q2 0 2 2v4h3l-5 5-5-5h3V7H1.5Z", "M1 16h5m8 0h5"),
    stepOver: () => step("M1.5 12V9q0-5 6-5h3q6 0 6 6h3l-4.5 5-5-5h3.3q0-3-3-3H8q-3.5 0-3.5 3v2Z", "M6 16h5"),
    stepReturn: () => step("M8 16V9q0-3 3-3h3V3l5 5-5 5v-3h-2.5v6Z", "M1 16h5m8 0h5"),
    dropFrame: () => [inset(-1, -2, 1, icons.stack()),
      path("M9 9q0 4 5 4v-3l5 5-5 5v-3q-7-1-7-7Z", "paper", "#2d77a4")],
    stepFilters: () => [icons.stepInto(), path("M10 4h4V1l5 5-5 5V8h-4Z", "amber", "#b8791b", 1.3)],
  });

  const cross = (light = false) => path("M2 5 5 2l5 5 5-5 3 3-5 5 5 5-3 3-5-5-5 5-3-3 5-5Z",
    light ? "#e7e7e7" : "graphite", "#585858", 1.5);
  const display = (error = false) => [box(1.5, 8, 8, 8, "glass", "#386794"), line("M2 17.5h6", "#5b8abb", 2),
    box(5.5, 2.5, 13, 10, "paper", "#5c94d5"), line("M7 6h8M7 9h10", "#7588b4", 1.35),
    error ? line("M7.5 5 13 10.5m0-5.5-5.5 5.5", "#e74747", 2.2) : []];
  const member = (letter) => [dot(7, 11, 4, "gray", "#797e8b"), inset(1, 2, .85, slash()),
    line(letter, "#276797", 1.6)];
  const collapse = () => [box(2, 3, 13, 13, "glass", "#9ba2b2"),
    box(5.5, 5.5, 12.5, 12.5, "paper", "#9299aa"), line("M7.5 12h8.5", "#356b94", 1.7)];

  Object.assign(icons, {
    collapse,
    link: () => [inset(0, 0, .8, arrow()), inset(4, 6, .8, flip(arrow()))],
    more: () => [3.5, 10, 16.5].map(y => dot(10, y, 2.25, "#fff", "#444")),
    sort: () => [line("M3 2v14", "#7faac9", 1.3), path("M0 14h6l-3 4Z", "#39617c"),
      line("M7 3q5-3 5 .5V9h2m-2-4H9q-4 0-2 3t5 0", "#208978", 2),
      line("M11 13v-2h8l-8 8h8v-2", "#8c4192", 2)],
    hideFields: () => [breakpoint(10, 9, 6.4), slash()],
    hideStatic: () => member("M18 3q-4-4-4 0 0 1 3 2t-1 4l-2-1"),
    hideLocal: () => member("M14 1v7h4"),
    public: () => green(10, 10, 4.5),
    details: () => [path("M1 5h18v9l-4 4H1Z", "paper", "#7888b1"),
      line("M10 2 1 12M6 2v10h3M4 15h1m2 0h1m2 0h1", "#33658f", 1.5)],
    variableTypes: () => [inset(0, 4, .6, flip(arrow())), line("M12 3v12h4m-4-5h4M12 5h5", "#5673a0", 1.4),
      path("M9 6l3-5 3 5Z", "#627dab"), box(16, 9, 3, 3, "red"), box(16, 14, 3, 3, "red")],
    remove: () => cross(),
    removeAll: () => [inset(0, 0, .8, cross(true)), inset(6, 6, .75, cross())],
    clear: () => [note(), inset(10, 10, .5, cross()), line("M11 11 19 19m0-8-8 8", "#444", 2)],
    lock: () => [box(2.5, 2, 16, 16, "paper", "edge"), box(13, 2, 5, 16, "glass", "#8c99b6"),
      line("M14 5h3M14 15h3", "#7990ae"), line("M2 14v-2a3.5 3.5 0 0 1 7 0v2", "#977525", 2),
      box(1, 13, 9, 6, "amber", "#966118", 1), line("M5.5 15v3", "#785115", 1.5)],
    stdout: () => display(),
    stderr: () => display(true),
    filter: () => path("M1.5 3.5h17l-7 7v5l-3 2v-7Z", "glass", "#476994", 1.3),
  });

  window.eclipseIcon = function eclipseIcon(name, size = 20) {
    installPaints();
    const key = Object.hasOwn(icons, name) ? name : "file";
    return svg("svg", {class: `ec-icon ec-icon-${key}`, viewBox: "0 0 20 20", width: size, height: size,
      style: "flex:none", "aria-hidden": true, "stroke-linejoin": "round", "stroke-linecap": "round"}, icons[key]());
  };

  // Each entry is a glyph followed by optional SWT button states.
  const launch = ["grip small", "new drop", "save disabled", "saveAll disabled", "grip small",
    "undo disabled", "redo disabled", "grip wide", "debug drop", "run drop", "coverage drop", "external drop", "grip small"];
  const search = ["openType", "resource", "search drop", "grip", "monitor", "grip", "skipBreakpoints"];
  const debug = ["resume", "suspend disabled", "terminate", "disconnect disabled", "stepInto", "stepOver",
    "stepReturn disabled", "separator", "dropFrame disabled", "stepFilters"];
  const editor = ["openDeclaration", "mark selected", "workingSet disabled", "wrap", "block", "paragraph"];
  const navigation = ["next drop", "previous drop", "lastEdit disabled", "nextEdit disabled", "back drop",
    "forward drop disabled", "separator", "pin"];
  const perspective = ["quickAccess", "grip small", "perspective", "separator"];
  const consoleTools = ["separator", "clear", "lock", "wrap", "stdout selected", "stderr selected",
    "separator", "pin", "monitor drop disabled", "new drop", "more"];
  const toolbars = {
    main: [...launch, "newPackage", "newClass drop", "grip", ...search, "grip small", ...editor, "grip", ...navigation],
    mainDebug: [...launch, ...search, "separator small", ...debug, "grip small", ...editor, "grip large", ...navigation],
    debug,
    explorer: ["collapse", "link", "separator", "workingSet disabled", "more"],
    explorerDebug: ["collapse", "removeAll disabled", "separator", "workingSet disabled", "more"],
    outline: ["workingSet disabled", "collapse", "sort", "hideFields", "hideStatic", "public", "hideLocal", "more"],
    variables: ["details disabled", "variableTypes selected", "collapse", "more"],
    console: ["terminate disabled", "remove", "removeAll", ...consoleTools],
    consoleDebug: ["terminate", "remove disabled", "removeAll disabled", ...consoleTools],
    problems: ["collapse", "filter drop", "separator", "more"],
  };

  function installToolbarStyle() {
    if (document.getElementById("ec-toolbar-style")) return;
    const style = document.createElement("style");
    style.id = "ec-toolbar-style";
    style.textContent = `
      .ec-toolbar, .ec-toolbar .ec-strip {
        display:flex; align-items:center; min-width:0; overflow:hidden; box-sizing:border-box;
      }
      .ec-toolbar { width:100%; height:100%; justify-content:flex-end; }
      .ec-toolbar .ec-strip { height:26px; }
      .ec-toolbar .ec-leading {
        flex:1; flex-wrap:wrap; align-content:flex-start;
      }
      .ec-toolbar .ec-trailing { flex:none; padding-right:7px; }
      .ec-toolbar-mainDebug .ec-trailing { padding-right:6px; }
      .ec-toolbar .ec-panel { flex-flow:row-reverse wrap; align-content:flex-start; }
      .ec-toolbar-outline, .ec-toolbar-variables { padding-right:2px; }
      .ec-toolbar-main, .ec-toolbar-mainDebug { background:#f8f8f8; box-shadow:inset 0 1px white; }
      .ec-toolbar .ec-action {
        display:flex; flex:none; align-items:center; box-sizing:border-box;
        width:27px; height:26px; padding-left:3px; position:relative;
      }
      .ec-toolbar .ec-action.quickAccess { width:42px; }
      .ec-toolbar .ec-leading .new { padding-left:4px; }
      .ec-toolbar .ec-action.drop { width:46px; }
      .ec-toolbar .ec-action.drop::after {
        content:""; width:9px; height:5px; background:black; margin-left:8px;
        clip-path:polygon(0 0, 100% 0, 50% 100%);
      }
      .ec-toolbar .ec-action.disabled { filter:grayscale(1); opacity:.53; }
      .ec-toolbar .ec-action.selected::before {
        content:""; position:absolute; inset:0 0 1px; background:#cce8ff;
        border:1px solid #99d1ff; border-radius:3px;
      }
      .ec-toolbar .ec-action.selected svg { position:relative; }
      .ec-toolbar .ec-action.separator { width:8px; padding-left:2px; }
      .ec-toolbar .ec-action.separator.small { width:7px; padding-left:1px; }
      .ec-toolbar .ec-action.separator::before {
        content:""; width:1px; height:22px; background:#888; box-shadow:1px 0 white;
      }
      .ec-toolbar .ec-action.grip { width:7px; padding-left:1px; }
      .ec-toolbar .ec-action.grip.small { width:6px; }
      .ec-toolbar .ec-action.grip.large { width:8px; padding-left:2px; }
      .ec-toolbar .ec-action.grip.wide { width:9px; padding-left:3px; }
      .ec-toolbar .ec-action.grip::before {
        content:""; width:3px; height:20px;
        background:repeating-linear-gradient(#efeeeb,#b6b0a5 2px,#e4e2df 3px,transparent 4px 5.33px);
      }`;
    document.head.append(style);
  }

  function strip(position, entries) {
    const row = document.createElement("div");
    row.className = `ec-strip ec-${position}`;
    for (const entry of entries) {
      const [name] = entry.split(" ");
      const item = document.createElement("span");
      item.className = `ec-action ${entry}`;
      if (name !== "separator" && name !== "grip") item.append(window.eclipseIcon(name));
      // Wrap away whole controls on the left of panel menus and on the right of the main strip.
      if (position === "panel") row.prepend(item);
      else row.append(item);
    }
    return row;
  }

  window.eclipseToolbar = function eclipseToolbar(kind) {
    installToolbarStyle();
    const bar = document.createElement("div");
    bar.setAttribute("aria-hidden", "true");
    const key = Object.hasOwn(toolbars, kind) ? kind : "";
    bar.className = `ec-toolbar ec-toolbar-${key}`;
    if (key === "main" || key === "mainDebug") {
      const views = key === "main" ? ["javaPerspective selected"] : ["javaPerspective", "debug selected"];
      bar.append(strip("leading", toolbars[key]), strip("trailing", [...perspective, ...views]));
    } else if (key) {
      bar.append(strip("panel", toolbars[key]));
    }
    return bar;
  };
})();
