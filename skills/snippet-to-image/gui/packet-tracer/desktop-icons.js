"use strict";

(() => {
  let paintId = 0;

  function element(parent, tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (parent) parent.append(node);
    return node;
  }

  window.ptDesktopIcon = kind => {
    const svg = element(null, "svg", {viewBox: "0 0 100 100", width: 100, height: 100,
      "aria-hidden": true, "stroke-linejoin": "round", "font-family": "Arial, sans-serif"});
    const defs = element(svg, "defs", {});
    const art = element(svg, "g", {});
    const ink = "#302e30";
    const path = (d, fill, stroke = "none", width = 1, attrs = {}) =>
      element(art, "path", {d, fill, stroke, "stroke-width": width, ...attrs});
    const line = (d, color, width = 1, attrs) => path(d, "none", color, width, attrs);
    const rect = (x, y, width, height, fill, stroke = "none", rx = 0, weight = 1) =>
      element(art, "rect", {x, y, width, height, fill, stroke, rx, "stroke-width": weight});
    const oval = (cx, cy, rx, ry, fill, stroke = "none", width = 1) =>
      element(art, "ellipse", {cx, cy, rx, ry, fill, stroke, "stroke-width": width});
    function text(x, y, value, size, fill, attrs = {}) {
      element(art, "text", {x, y, fill, "font-size": size, ...attrs}).textContent = value;
    }
    function ramp(colors, x2 = 0, y2 = 1) {
      const id = `pt-desktop-paint-${++paintId}`;
      const gradient = element(defs, "linearGradient", {id, x2, y2});
      colors.forEach((color, i) => element(gradient, "stop", {
        offset: i / (colors.length - 1), "stop-color": color,
      }));
      return `url(#${id})`;
    }
    function shadow(x = 5, y = 6, blur = 4) {
      art.style.filter = `drop-shadow(${x}px ${y}px ${blur}px rgb(0 44 101 / 47%))`;
    }
    const screen = () => ramp(["#89959b", "#70777c", "#4b4e51"], .5, 1);
    const steel = () => ramp(["#55585b", "#f7fbff", "#a5a7a8", "#454546"], 1, 0);

    function modem() {
      shadow(6, 6, 5);
      path("M5 8L52 4.5 94 13 93 28 51 42 5.5 23Z", ramp(["#f6edc4", "#ecf0e9", "#dbd5bb"], .75, 1), ink, 2);
      path("M6 9L51 20V40L6 22Z", ramp(["#e0e6de", "#fff8db"], 1, .4));
      line("M5 8L51 20 94 13M51 20V41", "#848789", 1.3);
      line("M7 10L50 21M53 21L91 15", "#fff");
      if (kind === "dial-up") {
        path("M10 13L20 15 19 24 16 23V25L12 23V21L9 20Z", "#717577");
        path("M25 17L46 22V33L25 26Z", "#f5f7f0", "#bbbfb7");
        path("M55 25L62 24V27L55 29Z", "#e7cc7e", "#777");
        path("M65 23L72 22V25L65 26Z", "#a5c6d3", "#777");
      } else {
        const red = ramp(["#ff9191", "#ee0105", "#7b0404"]);
        for (let i = 0; i < 5; i++) {
          const x = 25 + i * 5, y = 22 + i * 1.7;
          const led = oval(x, y, 1.45, 4.3, i === 4 ? "#8ee25c" : red, "#333", .65);
          led.setAttribute("transform", `rotate(11 ${x} ${y})`);
        }
      }
    }

    function lock(x, y) {
      const transform = `translate(${x} ${y})`;
      const shackle = "M9 18V9C9 -1 25 -1 25 9V17";
      line(shackle, "#171719", 5, {transform});
      line(shackle, steel(), 3, {transform});
      path("M0 18L6 13H32V31L27 36H0Z", "#818181", "#111", 1, {transform});
      path("M0 18L6 13H32L27 18Z", ramp(["#b9b9b9", "#ececec", "#999"], 1, 0), "#666", .6, {transform});
      path("M27 18L32 13V31L27 36Z", "#464543", "#161616", .6, {transform});
      path("M12 28a2.5 2.5 0 1 1 3 0v4h-3Z", "#323232", "#aaa", .45, {transform});
    }

    function terminal() {
      shadow(7, 6, 5);
      const command = kind === "command";
      const transform = command ? "translate(10 -5) scale(.87 .9)" : "";
      path("M5 12L79 6 82 51 19 67 9 66Z", ramp(["#d6e6f0", "#6eb3e8"], .05, 1), ink, 1.9, {transform});
      path("M13 12L77 7 79 50 19 65Z", ramp(["#d9e4eb", "#78bcf3"]), "#758b9e", .9, {transform});
      path("M18 14L75 9 76 48 24 61Z", screen(), "#c7d3d8", .8, {transform});
      line("M19 14L75 9 76 22", "#fff", 1.2, {transform});
      if (command) {
        rect(45, 16, 42, 17, ramp(["#f1f4f6", "#e4e5ce"]), "#7b8181");
        text(48, 28, "run", 13, "#151515", {transform: "translate(-12 0) scale(1.25 1)"});
      } else {
        line("M32.5 21.5L45 25 33 31.5", "#fff", 1.65);
        if (kind === "telnet") lock(60, 38);
      }
    }

    function globe() {
      shadow(6, 7, 4);
      oval(45, 34, 28.5, 28.5, "#0098d5", "#44271e", 1.7);
      path("M18 39C13 17 40 -3 61 12C75 40 44 67 21 46Z", ramp(["#ecf4fa", "#80c8ab"], .8, .4));
      path("M20 47C8 61 25 62 31 60C6 72 -2 62 14 40C26 23 60 3 77 6C85 8 84 16 79 25C76 14 41 28 20 47Z",
        ramp(["#fdd983", "#f8edc1", "#dbebfb"], 1, 0), ink, 1.8);
      line("M18 37Q43 9 73 7", "#fff5dc", 1.1);
      const mib = kind === "mib";
      rect(20, 27, 37, 19.5, mib ? "white" : "#eaecdc", "#989991", .4, .65);
      if (mib) text(21, 41, "M I B", 11, "black", {"font-family": "serif", "font-weight": 900, textLength: 31});
      else text(21.5, 41, "http:", 14, "#141618", {textLength: 32});
    }

    function monitor() {
      shadow(4, 5, 3.6);
      const firewall = kind.startsWith("firewall");
      const transform = firewall ? "translate(-8 0)" : "";
      const shell = ramp(["#fdf8df", "#e9d8a4", "#fff7d8"], 1, .2);
      path("M25 47L75 57 71 65 64 65 59 69 24 60Z", shell, ink, 1.7, {transform});
      path("M18 5L92 10 88 62 81 66 15.5 50Z", shell, ink, 2, {transform});
      path("M22 8L78 13 73 59 21 47Z", screen(), "#e1dece", 1, {transform});
      line("M85 10L80 65", "#948776", 1.2, {transform});
      line("M23 8L78 13", "#fff", 1, {transform});
      if (firewall) {
        text(20, 39, kind === "firewall" ? "IPv4" : "IPv6", 18, "white", {"font-weight": "bold"});
        bricks();
      } else if (kind === "vpn") {
        lock(59.5, 42.5);
      } else {
        const green = ramp(["#d8f4bf", "#8ac888", "#486849"]);
        const band = "M46 57C47 28 84 30 86 57";
        line(band, "#102710", 5.5);
        line(band, green, 3.4);
        line("M50 43Q64 30 79 42", green, 4.5);
        oval(47, 62, 7, 8, green, ink);
        oval(84, 62, 7, 8, green, ink);
        rect(47, 53, 5, 20, green, ink, 2);
        rect(79, 53, 5, 19, green, ink, 2);
        line("M86 68Q92 85 69 81", ink, 3);
        line("M86 68Q92 85 69 81", "#94bd79", 1.5);
        oval(68, 81.5, 5, 3.2, green, ink);
      }
    }

    function bricks() {
      path("M35 48L93 53 89 97 79 97 32 84Z", "#160c0d", "#140708", 1.4);
      const brick = ramp(["#d1726e", "#a33f3a", "#682020"], .25, 1);
      // Perspective increases the slope and the brick height toward the base.
      for (let r = 0; r < 5; r++) {
        const transform = `matrix(1 ${.08 + r * .037} -.08 1 ${35 - r * .65} ${48 + r * 7.2})`;
        for (let col = r % 2 ? -6 : 0; col < 48; col += 12) {
          const start = Math.max(col, 0), w = Math.min(12, col + 12, 48 - start) - 1;
          path(`M${start} 0h${w}v${6.1 + start * .036}h-${w}Z`, brick, "#270907", .6, {transform});
        }
        path("M48 0l9 -1v7l-9 2Z", "#672524", "#240808", .7, {transform});
      }
      path("M26 91C21 84 29 80 24 73Q30 74 29 80C35 73 25 68 34 57C32 69 45 68 40 80Q44 79 45 73C50 85 43 93 37 93Z",
        ramp(["#fc2100", "#ff3a00", "#ffdb00"]));
      path("M28 91C23 88 32 85 28 81Q34 83 31 88C41 81 31 76 35 71C42 78 39 81 39 85L44 81Q45 96 28 91Z", "#ffdc00");
      line("M27 93Q36 96 45 91", "#271600", 1.7);
    }

    function traffic() {
      shadow(4, 5, 3);
      const paper = ramp(["#ffc677", "#fffdf7"], 1, 0);
      for (let i = 5; i >= 0; i--) {
        const attrs = {transform: `translate(${17 + i * 5.4} ${24.5 - i * 4.25})`, opacity: i ? .45 - .058 * i : 1};
        path("M0 0H50V37H0Z", paper, "#10100d", 1.8, attrs);
        line("M0 0L25 25 50 0M0 37L19 19M50 37L31 19", "#23190c", 1.4, attrs);
      }
      path("M19 46H26V56H36V63H26V73H19V63H9V56H19Z", ramp(["#e6e6e6", "#8d8e8f"]), ink, 1.6);
    }

    function email() {
      shadow(4, 4, 3);
      const paper = ramp(["#ffc25d", "#fff2d7", "white"], 1, 0);
      path("M4 23L30 6Q37 2 44 6L69 23V60H4Z", paper, "black", 2.4);
      line("M4 23H69L37 47Z", "black", 1.7);
      path("M5 59L26 36H46L68 59Z", paper, "#1b1102", 2);
      rect(48, 39, 49, 57, "white", "black", 0, 2.4);
      for (let i = 0; i < 8; i++) rect(55, 45 + 5.9 * i, i < 6 ? 35 : 22, 3.1, "#707070");
      text(78, 90, "@", 14, "#454545", {"font-weight": 700});
    }

    function editor() {
      shadow(3, 5, 2.7);
      for (const offset of [10, 0]) {
        rect(33 + offset, 13 - offset, 54, 63, "white", "black", 0, 2.3);
        for (let i = 0; i < 8; i++) rect(41 + offset, 19 - offset + i * 6.5, 39, 3.2, "#676767");
      }
      path("M2 40Q14 26 19 33L45 66 48 89 29 80 2 47Z", "#f9c998", "#141414", 3);
      path("M8 54Q15 40 25 41L44 66 32 68 29 79Z", "#fff6bc", "#161819", 1.8);
      line("M11 49L31 73M15 45L33 67M20 42L39 67", "#3c3c3b", 1.45);
      path("M3 46Q12 34 20 34L25 41Q16 41 8 54Z", "#d1d1d1", "#151515", 2.8);
      path("M41 83L47 82 48 89Z", "#0d0e11");
    }

    function netflow() {
      shadow(3, 4, 3);
      oval(36, 39, 33, 33, ramp(["#c4e1ff", "#6099d5", "#284e80"], .85, .4), "black", 2.2);
      path("M15 65L38 37 70 32Q71 60 47 71Q29 76 15 65Z", ramp(["#f9e6d7", "#c26767", "#8d4242"]), "#101011", 1.4);
      path("M37 38L30 6Q63 2 70 32Z", ramp(["#fff", "#fffec2", "#756b51"], .15, 1), "black", 1.8);
      path("M37 38L13 6 30 -2Z", ramp(["#d7f3fc", "#699ba0", "#243e42"], .75, -.2), "#172124", 1.7);
      line("M17 64L38 38 30 1M38 38L14 7", "#fffbe6", 1.4);
      rect(60, 40, 34, 29, steel(), "#111", 3, 1.8);
      rect(63, 44, 25, 19, "#e5e5e5", "#565656", 1);
      path("M61 66H94L88 80H49V76Z", ramp(["#d0d0d0", "#585858", "#999"]), "black", 1.6);
      line("M61 69H89M59 72H87", "#ddd", 1.3);
      line("M93 66Q109 66 88 74Q103 76 90 80H87", "black", 1.8);
      path("M26 74H69V89A21.5 9 0 0 1 26 89Z", steel(), "black", 1.7);
      oval(47.5, 75, 21.5, 8, "#797979");
      path("M33 69L41 70 39 71 48 74 55 69 63 68 58 72 55 72 51 75 62 78 61 81 49 77 42 81H34L38 78 45 76 34 72 39 72Z", "#fff");
    }

    function iox() {
      shadow(3, 5, 3);
      path("M6 14L54 6 94 22 93 52 51 79 7 57Z", ramp(["#ece7d8", "#f5f4f2", "#aaa"], .3, 1), "#494847", 3);
      line("M6 14L52 36 94 22M52 36L51 79", "#999", 2);
      text(53, 68, "SDK", 22, "#3d4040", {transform: "translate(0 28) skewY(-28)", "font-weight": 700,
        "font-style": "italic", textLength: 39, lengthAdjust: "spacingAndGlyphs"});
      for (const [x, y, scale] of [[19, 57, 1], [42, 75, .67]]) {
        const transform = `translate(${x} ${y}) scale(${scale})`;
        path("M-2 -19H3L5 -13 9 -11 15 -14 18 -10 14 -5 15 -1 21 2 20 7 13 7 10 11 11 17 6 19 2 14 -1 14 -6 19 -11 16 -10 10 -13 7 -18 7 -19 2 -14 -1 -13 -5 -17 -10 -14 -14 -9 -11 -4 -13Z M-9 0A9 9 0 1 0 9 0A9 9 0 1 0 -9 0Z",
          "#373738", "#212121", .6, {transform, "fill-rule": "evenodd"});
        line("M-9 0A9 9 0 0 1 9 0", "#171719", 3, {transform});
      }
    }

    function folder() {
      shadow(3, 4, 2);
      rect(50, 59, 7, 15, steel(), "black");
      rect(13.5, 72.5, 78, 5, ramp(["#b3c4c7", "#5b666b"]), "black");
      rect(42.5, 70.5, 23, 9, ramp(["#aaa", "#777"]), "black");
      path("M17 60V7Q17 4 20 4H39L44 10H89Q94 10 94 15V62Z", "#fbd9ab", "black", 3.2);
      path("M17 61L25 21Q25 18 29 18H95Q99 18 97 24L89 60Q89 64 85 64H20Q17 64 17 61Z", "#fbd9ab", "black", 3.2);
    }

    function phone() {
      shadow(4, 6, 3.5);
      rect(6, 9, 69, 57, ramp(["#fff", "#bfc9d2"]), "#36434c", 4);
      rect(6, 9, 69, 8, ramp(["#b1bec5", "#253e50"]), "none", 2);
      line("M55 15L58 12M60 14H64M67 12L70 15M67 15L70 12", "white", 1.2);
      path("M24 49C17 48 17 36 25 37C25 26 37 23 43 31C48 25 56 29 54 37C65 36 64 49 56 49Z", "#99adc2", "#102438", 1.5);
      line("M20 39Q21 37 25 37Q25 27 34 27", "#cbdbe3", 1.1);
      rect(66, 41, 29, 51, steel(), "#353639", 5, 1.1);
      rect(69, 44, 23, 33, "#ddd", "#4c4e52", 1);
      rect(70, 48, 21, 28, ramp(["#677d96", "#182d44", "#203c58", "#030912"]));
      path("M70 56Q84 54 91 64Q79 60 70 68Z", ramp(["#cfeeff", "#132d4a"]));
      line("M75 44H86M69 78H92M70 88Q80 94 91 88", "#272d31");
      rect(70, 79, 21, 7, "#ddd", "#666", 2);
      for (const x of [71.5, 86]) line(`M${x} 81h3M${x} 83h3M${x} 85h3`, "#51565a");
      rect(76, 78, 9, 9, "#999", "#fff", 2);
      rect(78, 80, 5, 5, "#ddd", "#555", 1);
    }

    function charts() {
      const blue = "#416a9a", dark = "#3b5c84", yellow = "#ffdb93", grey = "#999";
      oval(26, 24, 20, 20, grey, "#616574", .7);
      path("M26 4A20 20 0 0 0 12 39L26 24Z", yellow);
      path("M12 39L26 24 46 27A20 20 0 0 1 12 39Z", blue);
      for (const [i, h] of [21, 24, 32, 18, 27, 37].entries()) rect(53 + i * 7, 42 - h, 6, h, blue, dark, 0, .5);
      rect(52, 48, 45, 5, dark);
      rect(77, 48, 20, 5, grey);
      for (let i = 0; i < 3; i++) {
        rect(6, 47 + 3 * i, 33 + (i % 2) * 9, 2.2, grey, dark, 0, .4);
        rect(20 + 3 * i, 47 + 3 * i, 1, 2, dark);
      }
      line("M7 59V94H40M55 59V95H95M48 22H52", "#888", .8);
      for (const [i, h] of [7, 32, 18, 24, 27, 16].entries()) rect(8 + i * 5.4, 93 - h, 4.3, h, i % 2 ? blue : grey, dark, 0, .5);
      path("M55 94L62 77 70 94Z", "#595959");
      path("M72 94L80 77 88 94Z", yellow);
      path("M80 94L88 57 95 94Z", grey, dark, .6);
      path("M64 94L71 67 77 94Z", dark);
    }

    switch (kind) {
      case "ip": {
        shadow(6, 7, 5);
        path("M6 7L89 3 92 28 8 52Z", ramp(["#fdf7e1", "#7c8a92"], 1, .5), ink, 2);
        const faces = ["M10 11L32 9 35 42 13 48Z", "M37 9L53 8 55 36 39 41Z",
          "M57 8L71 7 73 31 59 35Z", "M75 6L85 5 88 27 77 30Z"];
        faces.forEach((d, i) => path(d, i ? "#e7ebe5" : "#fbf4d6", "#737c83", 1.2));
        text(13, 35, "106", 17, ink, {transform: "rotate(-7 13 35)", textLength: 18, lengthAdjust: "spacingAndGlyphs"});
        break;
      }
      case "dial-up": case "pppoe": modem(); break;
      case "terminal": case "command": case "telnet": terminal(); break;
      case "browser": case "mib": globe(); break;
      case "wireless":
        line("M9 2Q-2 17 9 33M19 6Q9 17 19 28M26 12Q21 17 26 22M49 12Q54 17 49 22M56 6Q66 17 56 28M64 1Q78 17 64 33", "black", 2.4);
        path("M21 74L35 23H40L55 74H50L46 62H30L26 74Z M31 58H45L43 52H33Z M34 47H42L40 42H35Z M36 37H40L38 32H37Z",
          ramp(["#fffabb", "#fffbc4", "#fffef2"]), "black", 1.3, {"fill-rule": "evenodd"});
        oval(37.5, 18.5, 6, 6, "#fffac1", "black", 1.4);
        break;
      case "vpn": case "communicator": case "firewall": case "firewall6": monitor(); break;
      case "traffic": traffic(); break;
      case "email": email(); break;
      case "editor": editor(); break;
      case "netflow": netflow(); break;
      case "iox": iox(); break;
      case "tftp": folder(); break;
      case "bluetooth":
        shadow(3, 4, 3);
        rect(12.5, 6, 50, 77, ramp(["#2d93ff", "#0066cc", "#0066cc", "#0066cc", "#002c5a"], .3, 1), "#191b29", 22, 1.4);
        line("M13 31Q12 6 36 6Q49 6 56 14", "#97c6e9", 1.6);
        line("M25 34L48 56 37 69V22L48 35 25 56", "white", 4, {"stroke-linejoin": "miter"});
        break;
      case "iot-monitor": case "iot-ide": case "user-apps": phone(); break;
      case "supervisory": charts(); break;
    }
    return svg;
  };
})();
