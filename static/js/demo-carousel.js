(function () {
  var root = document.querySelector("[data-demo-carousel]");
  if (!root) return;

  var slides = Array.prototype.slice.call(root.querySelectorAll(".demo-slide"));
  var dots = Array.prototype.slice.call(root.querySelectorAll(".demo-dot"));
  var pause = root.querySelector(".demo-pause");
  var viewport = root.querySelector(".demo-viewport");
  var controls = root.querySelector(".demo-controls");
  if (!slides.length || dots.length !== slides.length || !pause || !viewport || !controls) return;

  var block = root.closest(".demo") || root;
  var motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var index = 0;
  var auto = !motion.matches;
  var hover = false;
  var focus = false;
  var timer = null;
  var touch = null;
  var interval = 10000;

  function reduced() {
    return motion.matches;
  }

  function disarm() {
    if (timer) {
      window.clearTimeout(timer);
      timer = null;
    }
  }

  function arm() {
    disarm();
    if (!auto || hover || focus) return;
    timer = window.setTimeout(function () {
      show(index + 1, false);
    }, interval);
  }

  function syncPause() {
    var stopped = !auto;
    pause.disabled = false;
    pause.setAttribute("aria-pressed", stopped ? "true" : "false");
    pause.setAttribute("aria-label", stopped ? "Включить смену примеров" : "Остановить смену примеров");
  }

  function show(next, fromUser) {
    index = (next + slides.length) % slides.length;
    if (fromUser) auto = false;
    slides.forEach(function (slide, position) {
      var active = position === index;
      slide.style.transform = "translateX(" + ((position - index) * 100) + "%)";
      slide.style.zIndex = active ? "1" : "0";
      slide.setAttribute("aria-hidden", active ? "false" : "true");
      slide.toggleAttribute("inert", !active);
    });
    dots.forEach(function (dot, position) {
      dot.setAttribute("aria-pressed", position === index ? "true" : "false");
    });
    syncPause();
    arm();
  }

  dots.forEach(function (dot, position) {
    dot.addEventListener("click", function () {
      show(position, true);
    });
  });

  pause.addEventListener("click", function () {
    auto = !auto;
    focus = false;
    if (!viewport.matches(":hover")) hover = false;
    syncPause();
    arm();
  });

  viewport.addEventListener("pointerenter", function (event) {
    if (event.pointerType === "touch") return;
    hover = true;
    disarm();
  });

  viewport.addEventListener("pointerleave", function (event) {
    if (event.pointerType === "touch") return;
    hover = false;
    arm();
  });

  block.addEventListener("focusin", function (event) {
    focus = !pause.contains(event.target);
    if (focus) disarm();
    else arm();
  });

  block.addEventListener("focusout", function (event) {
    if (block.contains(event.relatedTarget)) return;
    focus = false;
    arm();
  });

  viewport.addEventListener("touchstart", function (event) {
    if (event.touches.length !== 1) {
      touch = null;
      return;
    }
    var point = event.touches[0];
    touch = { x: point.clientX, y: point.clientY };
  }, { passive: true });

  viewport.addEventListener("touchend", function (event) {
    if (!touch || event.changedTouches.length !== 1) {
      touch = null;
      return;
    }
    var point = event.changedTouches[0];
    var dx = point.clientX - touch.x;
    var dy = point.clientY - touch.y;
    touch = null;
    if (Math.abs(dx) < 48 || Math.abs(dx) < Math.abs(dy)) return;
    show(index + (dx < 0 ? 1 : -1), true);
  }, { passive: true });

  viewport.addEventListener("touchcancel", function () {
    touch = null;
  }, { passive: true });

  if (typeof motion.addEventListener === "function") {
    motion.addEventListener("change", function () {
      if (reduced()) {
        auto = false;
        root.classList.remove("is-animated");
        syncPause();
        disarm();
      } else {
        root.classList.add("is-animated");
        syncPause();
      }
    });
  }

  show(0, false);
  controls.hidden = false;
  root.classList.add("is-ready");
  if (!reduced()) {
    window.requestAnimationFrame(function () {
      root.classList.add("is-animated");
    });
  }
})();
