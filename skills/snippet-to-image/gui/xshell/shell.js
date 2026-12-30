(() => {
    "use strict";

    function part(name, text) {
        const node = document.createElement("div");
        node.className = `xs-${name}`;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function tabBar({ tabs, active = 0 }, focused) {
        const bar = part("tabs");
        if (focused) bar.classList.add("is-focused");

        const list = part("tab-list");
        tabs.forEach((title, index) => {
            const tab = part("tab");
            if (index === active) tab.classList.add("is-active");
            tab.append(part("number", index + 1), part("title", title));
            list.append(tab);
        });

        const arrows = part("arrows");
        arrows.append(part("forward"));
        bar.append(list, part("new", "+"), arrows);
        return bar;
    }

    window.buildShell = ({ panes, focus = 0, frame = "session", split = 72 }) => {
        const workspace = document.getElementById("workspace");
        workspace.replaceChildren();
        workspace.style.gridTemplateColumns = panes.length === 1 ? "1fr" : `${split}% 1fr`;

        const terminals = panes.map((pane, index) => {
            const group = part("pane");
            if (frame === "session") group.append(tabBar(pane, index === focus));
            const terminal = part("terminal");
            group.append(terminal);
            workspace.append(group);
            return terminal;
        });

        // Only the tab list scrolls when the selected session is beyond the visible tabs.
        for (const tab of workspace.querySelectorAll(".xs-tab.is-active")) {
            tab.scrollIntoView({ block: "nearest", inline: "nearest" });
        }
        return terminals;
    };
    window.renderXshell = config => renderTerminalPanes(window.buildShell(config), config, {app: 'Xshell'});
})();
