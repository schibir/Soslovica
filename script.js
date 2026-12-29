(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var revealItems = document.querySelectorAll(".reveal");
  if (reduceMotion || !("IntersectionObserver" in window)) {
    revealItems.forEach(function (item) {
      item.classList.add("is-visible");
    });
  } else {
    var revealObserver = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            revealObserver.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -8% 0px" }
    );
    revealItems.forEach(function (item) {
      revealObserver.observe(item);
    });
  }

  var navToggle = document.querySelector(".nav-toggle");
  var body = document.body;

  function closeNav() {
    body.classList.remove("nav-open");
    if (navToggle) {
      navToggle.setAttribute("aria-expanded", "false");
    }
  }

  if (navToggle) {
    navToggle.addEventListener("click", function () {
      var isOpen = body.classList.toggle("nav-open");
      navToggle.setAttribute("aria-expanded", String(isOpen));
    });
  }

  document.querySelectorAll("#site-nav a").forEach(function (link) {
    link.addEventListener("click", closeNav);
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeNav();
    }
  });

  var yearNode = document.querySelector("[data-year]");
  if (yearNode) {
    yearNode.textContent = String(new Date().getFullYear());
  }

  var galleryButtons = Array.prototype.slice.call(
    document.querySelectorAll(".gallery-item[data-full]")
  );
  var lightbox = document.querySelector(".lightbox");
  var lightboxImage = lightbox ? lightbox.querySelector("img") : null;
  var lightboxCaption = lightbox ? lightbox.querySelector("figcaption") : null;
  var closeButton = lightbox ? lightbox.querySelector(".lightbox-close") : null;
  var prevButton = lightbox ? lightbox.querySelector(".lightbox-prev") : null;
  var nextButton = lightbox ? lightbox.querySelector(".lightbox-next") : null;
  var currentIndex = 0;
  var lastFocused = null;

  function renderLightbox(index) {
    if (!galleryButtons.length || !lightboxImage) {
      return;
    }
    currentIndex = (index + galleryButtons.length) % galleryButtons.length;
    var button = galleryButtons[currentIndex];
    var image = button.querySelector("img");
    lightboxImage.src = button.getAttribute("data-full");
    lightboxImage.alt = image ? image.alt : "";
    if (lightboxCaption) {
      lightboxCaption.textContent = button.getAttribute("data-caption") || "";
    }
  }

  function openLightbox(index) {
    if (!lightbox) {
      return;
    }
    lastFocused = document.activeElement;
    renderLightbox(index);
    lightbox.hidden = false;
    body.classList.add("lightbox-open");
    if (closeButton) {
      closeButton.focus();
    }
  }

  function closeLightbox() {
    if (!lightbox || lightbox.hidden) {
      return;
    }
    lightbox.hidden = true;
    body.classList.remove("lightbox-open");
    lightboxImage.removeAttribute("src");
    if (lastFocused && typeof lastFocused.focus === "function") {
      lastFocused.focus();
    }
  }

  galleryButtons.forEach(function (button, index) {
    button.addEventListener("click", function () {
      openLightbox(index);
    });
  });

  if (closeButton) {
    closeButton.addEventListener("click", closeLightbox);
  }

  if (prevButton) {
    prevButton.addEventListener("click", function () {
      renderLightbox(currentIndex - 1);
    });
  }

  if (nextButton) {
    nextButton.addEventListener("click", function () {
      renderLightbox(currentIndex + 1);
    });
  }

  if (lightbox) {
    lightbox.addEventListener("click", function (event) {
      if (event.target === lightbox) {
        closeLightbox();
      }
    });
  }

  document.addEventListener("keydown", function (event) {
    if (!lightbox || lightbox.hidden) {
      return;
    }
    if (event.key === "Escape") {
      closeLightbox();
    } else if (event.key === "ArrowLeft") {
      renderLightbox(currentIndex - 1);
    } else if (event.key === "ArrowRight") {
      renderLightbox(currentIndex + 1);
    } else if (event.key === "Tab") {
      var focusable = lightbox.querySelectorAll("button");
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });
})();
