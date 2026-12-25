(() => {
    "use strict";

    const menus = [["文件", "F"], ["编辑", "E"], ["查看", "V"], ["窗口", "W"]];
    const groups = [["停止"], ["保存", "载入"], ["剪切", "复制", "粘贴"], ["清除", "自动换行"]];

    // Each icon is painted back to front on the original 16-pixel grid.
    const icons = {
        "停止": [
            ["#840909", "M0 0H15V15H0Z"],
            ["#f36969", "M1 1H14V14H1Z"],
            ["#cc0000", "M2 2H13V13H2Z"],
            ["#f67777", "M2 2H13V3H2Z"],
            ["#e54d4d", "M2 3H13V4H2Z"],
            ["#dd3030", "M2 4H13V5H2Z"],
            ["#d31212", "M2 5H13V6H2Z"],
            ["#ea0000", "M2 12H13V13H2Z"],
        ],
        "保存": [
            ["#a9a9aa", "M0 0H15V14H0Z"],
            ["var(--nc-disk, #1c1e26)", "M1 0H15V14H1Z"],
            ["#61646a", "M2 0H14V8H2Z"],
            ["#dfe5ec", "M3 0H13V7H3Z"],
            ["#f39800", "M3 1H13V3H3Z"],
            ["#ee7400", "M8 1H13V3H8Z"],
            ["#fff", "M3 3H13V4H3Z"],
            ["#696a70", "M3 14V10L4 9H11L12 10V14Z"],
            ["#c6c6c5", "M4 10H11V13H4Z"],
            ["#11131b", "M5 10H7V13H5Z"],
        ],
        "载入": [
            ["#d8b46e", "M0 3H6L7 2H12L14 4V13H0Z"],
            ["#fff3ad", "M1 4H7V3H12V4H13V11H1Z"],
            ["#fff", "M8 3H11V4H8Z"],
            ["#d1ab61", "M0 14L2.5 6H16L14 14Z"],
            ["#faeea8", "M1 13L3 7H15L13 13Z"],
            ["#edcf86", "M1 13L2.6 8H14.6L13 13Z"],
            ["#a6823e", "M0 13H14L13 14H0Z"],
        ],
        "剪切": [
            ["var(--nc-blade, #464646)", "M4 10L13 0H14Q13 5 6 10Z"],
            ["#858585", "M3 0H4L12 10H10Q4 6 3 0Z"],
            ["#ccc", "M3 1L9 8Q4 5 3 1M7 7H8V8H7Z"],
            ["var(--nc-grip, #163e5f)", "M7 8Q8 15 3.5 15C-1 15 0 9 4 9ZM5.8 10C1 9 1.4 14 3.5 14Q6 14 5.8 10Z"],
            ["var(--nc-grip, #163e5f)", "M9 8Q8 15 12.5 15C17 15 16 9 12 9ZM10.2 10C15 9 14.6 14 12.5 14Q10 14 10.2 10Z"],
        ],
        "复制": [
            ["#adbfbe", "M5 0H12L15 3V12H5Z"],
            ["#e1f1f1", "M6 1H11V4H14V11H6Z"],
            ["#fff", "M12 1L14 3H12Z"],
            ["#bdcece", "M9 5H13V6H9ZM9 7H13V8H9ZM1 3H8L11 6V15H1Z"],
            ["#f5fcfc", "M2 4H7V7H10V14H2ZM8 4L10 6H8Z"],
            ["#b3c5c5", "M3 8H9V9H3ZM3 10H9V11H3ZM3 12H7V13H3Z"],
            ["#879999", "M1 14H11V15H1ZM11 11H15V12H11Z"],
        ],
        "粘贴": [
            ["#9e5b32", "M2 1H14V15H2Z"],
            ["#683430", "M2 14H14V15H2Z"],
            ["#e2f3f3", "M3 3H13V13H3Z"],
            ["#f9fdfd", "M3 3H13V9H3Z"],
            ["#98989e", "M4 2H6V0H10V2H12V4H4Z"],
            ["#dadadc", "M5 2H7V1H9V2H11V3H5Z"],
            ["#c1b39f", "M4 6H12V7H4ZM4 8H8V9H4ZM9 8H11V9H9ZM4 10H6V11H4ZM7 10H10V11H7Z"],
        ],
        "清除": [
            ["var(--nc-bin, #2c2c2d)", "M2 3H14L11 14Q8 16 5 14Z"],
            ["var(--nc-bin-light, #6a6a6a)", "M2 4H6L7 15L4 14Z"],
            ["var(--nc-bin-shade, #181819)", "M6 5H10L9 15H7Z"],
            ["var(--nc-bin-light, #48484a)", "M10 5H12L10 14H9Z"],
            ["#616164", "M2 3Q2 1 8 1T14 3Q14 5 8 5T2 3Z"],
            ["#bdbdc3", "M4 3L5 1L7 2L8 0L9 2L11 0L12 3L9 4Z"],
            ["#fff", "M4 2L6 1L7 3L5 4ZM8 2L10 0V2Z"],
        ],
        "自动换行": [
            ["#7a7a7a", "M0 0H16V13H0Z"],
            ["#b4b4b4", "M0 0H16V3H0Z"],
            ["#53535c", "M10 1H11V2H10ZM12 1H13V2H12ZM14 1H15V2H14Z"],
            ["#fff", "M1 3H15V12H1Z"],
            ["#dcecec", "M2 4H10V9H8V11H2Z"],
            ["#a0afaf", "M2 4H4V5H2ZM5 4H10V5H5ZM2 6H3V7H2ZM4 6H5V7H4ZM6 6H10V7H6ZM2 8H4V9H2ZM5 8H10V9H5ZM2 10H3V11H2ZM4 10H8V11H4Z"],
            ["#b91718", "M12 4Q17 6.5 12 9V10L10 8.5L12 7V8Q15 6.5 12 5Z"],
        ],
    };

    function icon(label) {
        const ns = "http://www.w3.org/2000/svg";
        const svg = document.createElementNS(ns, "svg");
        svg.setAttribute("viewBox", "0 0 16 16");
        svg.setAttribute("aria-hidden", "true");
        for (const [fill, d] of icons[label]) {
            const path = document.createElementNS(ns, "path");
            path.setAttribute("fill", fill);
            path.setAttribute("d", d);
            svg.append(path);
        }
        return svg;
    }

    window.buildToolbar = (host, dark) => {
        const menu = document.createElement("div");
        menu.className = "nc-menu";
        for (const [label, key] of menus) {
            const item = document.createElement("span");
            const mnemonic = document.createElement("u");
            mnemonic.textContent = key;
            item.append(label, "(", mnemonic, ")");
            menu.append(item);
        }

        const actions = document.createElement("div");
        actions.className = "nc-actions";
        for (const labels of groups) {
            const group = document.createElement("div");
            group.className = "nc-group";
            for (const label of labels) {
                const item = document.createElement("span");
                item.className = "nc-command";
                if (label === "自动换行") item.classList.add("nc-checked");
                item.append(icon(label), label);
                group.append(item);
            }
            actions.append(group);
        }
        host.classList.toggle("nc-dark", dark);
        host.replaceChildren(menu, actions);
    };
})();
