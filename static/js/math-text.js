(function () {
  function fractionNode(numerator, denominator) {
    var frac = document.createElement("span");
    frac.className = "math-frac";
    frac.setAttribute("aria-label", numerator + "/" + denominator);
    var top = document.createElement("span");
    var bottom = document.createElement("span");
    top.className = "math-num";
    bottom.className = "math-den";
    top.textContent = numerator;
    bottom.textContent = denominator;
    top.setAttribute("aria-hidden", "true");
    bottom.setAttribute("aria-hidden", "true");
    frac.appendChild(top);
    frac.appendChild(bottom);
    return frac;
  }

  function renderMath(node, value) {
    var source = String(value || "").replace(/^\s+|\s+$/g, "");
    var pattern = /\(\s*(\d*[A-Za-z]|\d+)\s*\/\s*(\d+)\s*\)|(\d*[A-Za-z]|\d+)\s*\/\s*(\d+)/g;
    var cursor = 0;
    var found;
    node.setAttribute("data-plain", source);
    node.textContent = "";
    found = pattern.exec(source);
    while (found) {
      if (found.index > cursor) {
        node.appendChild(document.createTextNode(source.slice(cursor, found.index)));
      }
      node.appendChild(fractionNode(found[1] || found[3], found[2] || found[4]));
      cursor = pattern.lastIndex;
      found = pattern.exec(source);
    }
    if (cursor < source.length) {
      node.appendChild(document.createTextNode(source.slice(cursor)));
    }
  }

  function renderAll(root) {
    var scope = root || document;
    scope.querySelectorAll(".math-text").forEach(function (node) {
      renderMath(node, node.getAttribute("data-plain") || node.textContent);
    });
  }

  window.renderMathText = renderMath;
  renderAll(document);
})();
