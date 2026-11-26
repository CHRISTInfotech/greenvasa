if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch((error) => {
      console.warn("GreenVasa could not register offline support:", error);
    });
  });
}
const vehicleFields = document.querySelector("#vehicle-fields");
const itemFields = document.querySelector("#item-fields");
const categorySelect = document.querySelector("#id_category");

if (categorySelect) {
  const categorySlugs = JSON.parse(document.querySelector("#listing-category-slugs").textContent);
  const categorySearch = document.querySelector("#category-search");
  const categorySearchResults = document.querySelector("#category-search-results");
  const newCategoryField = document.querySelector("#new-category-field");
  const newCategoryInput = document.querySelector("#id_new_category");
  if (categorySearch && categorySearchResults) {
    const options = Array.from(categorySelect.options).filter((option) => option.value);
    const hideResults = () => {
      categorySearchResults.hidden = true;
      categorySearch.setAttribute("aria-expanded", "false");
    };
    const showMatches = () => {
      const query = categorySearch.value.trim().toLocaleLowerCase();
      categorySearchResults.replaceChildren();
      if (!query) {
        hideResults();
        return;
      }
      const matches = options.filter((option) => option.textContent.trim().toLocaleLowerCase().includes(query));
      if (!matches.length) {
        const empty = document.createElement("div");
        empty.className = "category-search-empty";
        empty.textContent = "No matching categories";
        categorySearchResults.appendChild(empty);
      } else {
        matches.slice(0, 12).forEach((option) => {
          const result = document.createElement("button");
          result.type = "button";
          result.className = "category-search-option";
          result.setAttribute("role", "option");
          result.textContent = option.textContent.trim();
          result.addEventListener("click", () => {
            categorySelect.value = option.value;
            categorySearch.value = option.textContent.trim();
            hideResults();
            categorySelect.dispatchEvent(new Event("change", { bubbles: true }));
          });
          categorySearchResults.appendChild(result);
        });
      }
      categorySearchResults.hidden = false;
      categorySearch.setAttribute("aria-expanded", "true");
    };
    const selectedOption = categorySelect.options[categorySelect.selectedIndex];
    if (categorySelect.value && selectedOption) categorySearch.value = selectedOption.textContent.trim();
    categorySearch.addEventListener("input", showMatches);
    categorySearch.addEventListener("keydown", (event) => {
      if (event.key === "Escape") hideResults();
    });
    document.addEventListener("click", (event) => {
      if (!categorySearchResults.contains(event.target) && event.target !== categorySearch) hideResults();
    });
  }
  const conditionField = document.querySelector("#condition-field");
  const conditionLabel = document.querySelector("#condition-label");
  const conditionInput = document.querySelector("#id_condition");
  const conditionHelp = document.querySelector("#condition-help");
  const priceField = document.querySelector("#price-field");
  const priceInput = document.querySelector("#id_price");
  const priceLabel = document.querySelector("#price-label");
  const priceHelp = document.querySelector("#price-help");
  const customTitle = document.querySelector("#custom-details-title");
  const customHelp = document.querySelector("#custom-details-help");
  const customExample = document.querySelector("#custom-details-example");
  const formTitle = document.querySelector("#listing-form-title");
  const listingTitle = document.querySelector("#id_title");
  const description = document.querySelector("#id_description");
  const detailsStepTitle = document.querySelector("#listing-step-title-1");
  const detailsStepLabel = document.querySelector('[data-step-indicator="1"] .listing-form-stepper__label');
  const vehicleCategory = vehicleFields?.dataset.vehicleCategory;
  let currentCategorySlug = "";
  let lastNonFreePrice = priceInput?.value || "";
  const detailConfigs = {
    vehicles: ["Vehicle notes", "Add useful specifications not covered by the vehicle fields.", "Examples: trim, service history, insurance expiry, or included accessories."],
    "mobiles-tablets": ["Phone and tablet details", "Add useful specifications, one per row.", "Examples: model, storage, battery health, screen size, or included accessories."],
    electronics: ["Electronics details", "Add specifications that help someone compare this item.", "Examples: model, screen size, connectivity, included accessories, or compatibility."],
    appliances: ["Appliance details", "Add the appliance specifications buyers usually check.", "Examples: appliance type, capacity, power rating, dimensions, or included accessories."],
    furniture: ["Furniture details", "Add measurements and material details.", "Examples: room, material, length, width, height, or seating capacity."],
    "kitchen-dining": ["Kitchen and dining details", "Describe the useful features or set contents.", "Examples: material, number of pieces, capacity, dimensions, or suitable appliance."],
    "home-decor-garden": ["Home and garden details", "Add size, material, or care information.", "Examples: dimensions, material, plant type, sunlight needs, or pot size."],
    "books-education": ["Book and education details", "Add information that helps learners identify the item.", "Examples: author, subject, edition, class level, language, or course format."],
    "sports-fitness": ["Sports and fitness details", "Add the specifications someone needs to choose the right gear.", "Examples: sport, size, equipment type, measurements, or included accessories."],
    "kids-baby": ["Kids and baby details", "Add age or size guidance and important product details.", "Examples: recommended age, size, material, safety features, or included pieces."],
    "fashion-accessories": ["Fashion details", "Add sizing and material information.", "Examples: size, brand, colour, material, fit, or measurements."],
    "musical-instruments": ["Instrument details", "Add details about the instrument and what is included.", "Examples: instrument type, size, model, skill level, or included case/accessories."],
    "tools-hardware": ["Tools and hardware details", "Add the specifications needed to identify the right tool.", "Examples: tool type, size, power rating, material, or included attachments."],
    pets: ["Pet care details", "Share helpful information with a potential adopter.", "Examples: animal type or breed, age, vaccination status, temperament, and care needs."],
    free: ["Free item details", "Help neighbours understand what is available and its condition.", "Examples: dimensions, item contents, pickup requirements, or any defects."],
    wanted: ["Wanted item details", "Describe what you are looking for so neighbours can match it.", "Examples: preferred model, size, age range, condition, or must-have features."],
    services: ["Service details", "Describe the service and how it can be arranged.", "Examples: service type, availability, experience, service area, or materials included."],
    others: ["Item details", "Add any useful specifications for this item.", "Examples: size, material, age, included accessories, or pickup requirements."],
  };
  const noConditionCategories = new Set(["pets", "services"]);
  const optionalConditionCategories = new Set(["wanted"]);
  const noStandardDetailsCategories = new Set(["vehicles", "pets", "wanted", "services"]);
  const formTitles = {
    pets: "Rehome a pet",
    free: "Give an item away",
    wanted: "Post a wanted request",
    services: "Offer a service",
  };
  const titlePrompts = {
    vehicles: "e.g. 2018 Honda City petrol",
    pets: "e.g. Friendly 2-year-old indie cat",
    free: "e.g. Free study table in good condition",
    wanted: "e.g. Looking for a study table",
    services: "e.g. Home maths tutoring",
  };
  const descriptionPrompts = {
    vehicles: "Mention service history, ownership, paperwork, and any known issues.",
    pets: "Share the pet's age, temperament, health, vaccination status, and care needs.",
    free: "Describe the item’s condition, what is included, and pickup arrangements.",
    wanted: "Describe the item you need, preferred condition, and any must-have features.",
    services: "Describe the service, your experience, availability, and the areas you cover.",
  };
  const updateCategoryFields = () => {
    const slug = categorySlugs[categorySelect.value] || "";
    const isVehicle = slug === "vehicles";
    const isFree = slug === "free";
    if (newCategoryField) {
      newCategoryField.hidden = slug !== "others";
      if (slug !== "others" && newCategoryInput) newCategoryInput.value = "";
    }
    if (priceInput && currentCategorySlug === "free" && !isFree && priceInput.value === "0") {
      priceInput.value = lastNonFreePrice;
    } else if (priceInput && currentCategorySlug !== "free" && !isFree) {
      lastNonFreePrice = priceInput.value;
    }
    const config = detailConfigs[slug] || ["Product details", "Add useful information about this product.", "Examples: model, size, material, age, or included accessories."];
    const conditionVisible = !noConditionCategories.has(slug);
    if (vehicleFields) vehicleFields.hidden = !isVehicle;
    if (itemFields) itemFields.hidden = isVehicle || noStandardDetailsCategories.has(slug);
    if (conditionField) conditionField.hidden = !conditionVisible;
    if (conditionLabel && optionalConditionCategories.has(slug)) conditionLabel.textContent = "Preferred condition (optional)";
    else if (conditionLabel) conditionLabel.textContent = "Condition";
    if (conditionInput) conditionInput.required = conditionVisible && !optionalConditionCategories.has(slug);
    if (conditionHelp) {
      conditionHelp.textContent = optionalConditionCategories.has(slug)
        ? "Choose a preferred condition, or leave this blank."
        : "";
      conditionHelp.hidden = !optionalConditionCategories.has(slug);
    }
    if (priceLabel) priceLabel.textContent = ({
      pets: "Adoption / rehoming fee",
      services: "Service fee",
      wanted: "Budget / offer",
    })[slug] || "Price";
    if (priceHelp) priceHelp.textContent = slug === "wanted"
      ? "Enter 0 if you are flexible about the budget."
      : slug === "free"
        ? "Free listings are always posted at no cost."
        : "Enter 0 if you’re giving this item away for free.";
    if (priceField) priceField.hidden = isFree;
    if (priceInput) {
      priceInput.required = !isFree;
      if (isFree) {
        if (currentCategorySlug !== "free") lastNonFreePrice = priceInput.value;
        priceInput.value = "0";
      }
    }
    if (customTitle) customTitle.textContent = `${config[0]} (optional)`;
    if (customHelp) customHelp.textContent = config[1];
    if (customExample) {
      customExample.textContent = config[2];
      customExample.hidden = false;
    }
    if (formTitle) formTitle.textContent = formTitles[slug] || "Post an item";
    if (listingTitle) listingTitle.placeholder = titlePrompts[slug] || "Add a clear product name";
    if (description) description.placeholder = descriptionPrompts[slug] || "Describe the item, its condition, and anything a buyer should know.";
    const stepTitle = isVehicle ? "Vehicle details"
      : slug === "pets" ? "Pet details"
        : slug === "services" ? "Service details"
          : slug === "wanted" ? "Wanted item details"
            : "More details";
    if (detailsStepTitle) detailsStepTitle.textContent = stepTitle;
    if (detailsStepLabel) detailsStepLabel.textContent = stepTitle;
    currentCategorySlug = slug;
  };
  categorySelect.addEventListener("change", updateCategoryFields);
  updateCategoryFields();
}

const detailRows = document.querySelector("#detail-rows");
const addDetail = document.querySelector("#add-detail");
if (detailRows && addDetail) {
  const MAX_DETAILS = 8;
  const refresh = () => { addDetail.hidden = detailRows.children.length >= MAX_DETAILS; };
  addDetail.addEventListener("click", () => {
    detailRows.appendChild(document.querySelector("#detail-template").content.cloneNode(true));
    refresh();
  });
  detailRows.addEventListener("click", (event) => {
    if (event.target.classList.contains("remove-detail")) {
      event.target.closest(".detail-row").remove();
      refresh();
    }
  });
  refresh();
}

const backToTop = document.querySelector("#back-to-top");
if (backToTop) {
  const footer = document.querySelector("body > footer");
  const mobileViewport = window.matchMedia("(max-width: 767px)");
  let scrollAnimationFrame = null;
  const updateBackToTop = () => {
    const visible = window.scrollY > 300;
    backToTop.classList.toggle("is-visible", visible);
    if (visible) backToTop.removeAttribute("hidden");

    // Lift the control above the footer while its links are on screen.
    backToTop.style.removeProperty("bottom");
    if (visible && footer) {
      const footerTop = footer.getBoundingClientRect().top;
      if (footerTop < window.innerHeight) {
        const defaultBottom = mobileViewport.matches ? 88 : 20;
        const lift = Math.max(0, window.innerHeight - footerTop + 16);
        backToTop.style.bottom = `calc(${defaultBottom}px + env(safe-area-inset-bottom) + ${lift}px)`;
      }
    }
  };

  window.addEventListener("scroll", updateBackToTop, { passive: true });
  window.addEventListener("resize", updateBackToTop);
  updateBackToTop();
  backToTop.addEventListener("click", () => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (scrollAnimationFrame !== null) cancelAnimationFrame(scrollAnimationFrame);
    if (reduceMotion) {
      window.scrollTo({ top: 0, behavior: "instant" });
      document.getElementById("page-top")?.focus({ preventScroll: true });
      return;
    }

    const startY = window.scrollY;
    const duration = Math.min(1600, Math.max(900, startY * 0.3));
    let startTime = null;
    const animateToTop = (time) => {
      if (startTime === null) startTime = time;
      const progress = Math.min((time - startTime) / duration, 1);
      const easedProgress = progress < 0.5
        ? 4 * progress * progress * progress
        : 1 - Math.pow(-2 * progress + 2, 3) / 2;
      window.scrollTo({ top: startY * (1 - easedProgress), behavior: "instant" });

      if (progress < 1) {
        scrollAnimationFrame = requestAnimationFrame(animateToTop);
      } else {
        scrollAnimationFrame = null;
        document.getElementById("page-top")?.focus({ preventScroll: true });
      }
    };
    scrollAnimationFrame = requestAnimationFrame(animateToTop);
  });
}

const desktopNav = document.querySelector(".gv-navbar__links");
const navPill = desktopNav?.querySelector(".gv-nav-pill");
const headerInner = document.querySelector(".gv-navbar__inner");
if (desktopNav && navPill && headerInner) {
  const desktopNavViewport = window.matchMedia("(min-width: 1024px)");
  const navLinks = [...desktopNav.querySelectorAll(".gv-nav-link")];
  const activeNavLink = () => desktopNav.querySelector(".gv-nav-link--active");
  const activePillTarget = () => headerInner.querySelector(".gv-nav-link--active, .gv-pill-action--active");
  const pillTargets = [...headerInner.querySelectorAll(".gv-nav-link, .gv-pill-action")];
  const movePill = (link) => {
    if (!desktopNavViewport.matches || !link) {
      navPill.classList.remove("is-visible");
      return;
    }
    const targetRect = link.getBoundingClientRect();
    const headerRect = headerInner.getBoundingClientRect();
    navPill.style.width = `${targetRect.width}px`;
    navPill.style.height = `${targetRect.height}px`;
    navPill.style.transform = `translate(${targetRect.left - headerRect.left}px, ${targetRect.top - headerRect.top}px)`;
    navPill.classList.add("is-visible");
  };
  const setActiveNavLink = (link) => {
    navLinks.forEach((navLink) => navLink.classList.toggle("gv-nav-link--active", navLink === link));
    movePill(link);
  };

  navPill.classList.add("is-initializing");
  movePill(activePillTarget());
  requestAnimationFrame(() => navPill.classList.remove("is-initializing"));

  headerInner.addEventListener("pointerover", (event) => {
    const link = event.target.closest?.(".gv-nav-link, .gv-pill-action");
    if (link && pillTargets.includes(link)) movePill(link);
  });
  headerInner.addEventListener("pointerleave", () => movePill(activePillTarget()));
  headerInner.addEventListener("focusin", (event) => {
    const link = event.target.closest?.(".gv-nav-link, .gv-pill-action");
    if (link && pillTargets.includes(link)) movePill(link);
  });
  headerInner.addEventListener("focusout", () => {
    window.setTimeout(() => {
      const focusedLink = headerInner.contains(document.activeElement)
        ? document.activeElement.closest?.(".gv-nav-link, .gv-pill-action")
        : null;
      movePill(focusedLink || activePillTarget());
    }, 0);
  });

  window.addEventListener("resize", () => movePill(activePillTarget()));
  desktopNavViewport.addEventListener("change", () => movePill(activePillTarget()));
  if (document.fonts?.ready) document.fonts.ready.then(() => movePill(activePillTarget()));

  const hero = document.querySelector(".home-hero");
  const browseSection = document.querySelector("#browse");
  if (hero && browseSection) {
    let scrollSpyFrame = null;
    const updateScrollSpy = () => {
      scrollSpyFrame = null;
      const navbar = document.querySelector("#gv-navbar");
      const browseIsCurrent = browseSection.getBoundingClientRect().top <= (navbar?.offsetHeight || 0) + 48;
      const target = navLinks.find((link) => link.textContent.trim() === (browseIsCurrent ? "Browse" : "Home"));
      if (target && target !== activeNavLink()) setActiveNavLink(target);
    };
    window.addEventListener("scroll", () => {
      if (scrollSpyFrame === null) scrollSpyFrame = requestAnimationFrame(updateScrollSpy);
    }, { passive: true });
    updateScrollSpy();
  }
}

document.body.addEventListener("htmx:afterSettle", (event) => {
  if (window.location.hash !== "#listing-results" || !event.detail?.target?.matches?.("#browse")) return;
  const results = document.getElementById("listing-results");
  if (!results) return;
  const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
  results.scrollIntoView({ behavior, block: "start" });
});

// ── Explore categories: Tooltip for truncated category names ────────
(function initCategoryTooltips() {
  if (window.__categoryTooltipInitialized) return;
  window.__categoryTooltipInitialized = true;

  function getTip() {
    var t = document.getElementById("category-tooltip");
    if (!t) {
      t = document.createElement("div");
      t.id = "category-tooltip";
      t.setAttribute("role", "tooltip");
      t.setAttribute("aria-hidden", "true");
      t.className = "category-tooltip pointer-events-none fixed z-[9999] whitespace-nowrap text-white text-xs opacity-0 transition-opacity duration-150";
      document.body.appendChild(t);
    } else if (t.parentElement !== document.body) {
      document.body.appendChild(t);
    }
    return t;
  }

  var active = null;

  function isTruncated(label) {
    if (!label) return false;
    return label.scrollWidth > label.clientWidth;
  }

  function updateAll() {
    var band = document.querySelector(".home-category-band");
    if (!band) return;
    band.querySelectorAll(".category-icon-label").forEach(function(label) {
      label.dataset.truncated = isTruncated(label) ? "true" : "false";
    });
  }

  function pos(link, tip) {
    if (!link || !tip) return;
    var r = link.getBoundingClientRect();
    var tw = tip.offsetWidth;
    var th = tip.offsetHeight;
    var pad = 8;
    var left = r.left + (r.width - tw) / 2;
    if (left < pad) left = pad;
    else if (left + tw > window.innerWidth - pad) left = window.innerWidth - pad - tw;
    var top = r.top - th - 6;
    if (top < pad) top = r.bottom + 6;
    tip.style.left = Math.round(left) + "px";
    tip.style.top = Math.round(top) + "px";
  }

  function show(link) {
    var label = link.querySelector(".category-icon-label");
    if (!label) return;
    if (!isTruncated(label) && label.dataset.truncated !== "true") return;
    var text = label.getAttribute("title") || link.getAttribute("title") || label.textContent.trim();
    if (!text) return;
    var tip = getTip();
    tip.textContent = text;
    active = link;
    pos(link, tip);
    tip.classList.add("is-visible");
  }

  function hide(link) {
    if (active && (!link || active === link)) {
      active = null;
      var tip = document.getElementById("category-tooltip");
      if (tip) tip.classList.remove("is-visible");
    }
  }

  document.addEventListener("mouseover", function(e) {
    var link = e.target.closest && e.target.closest(".home-category-band .category-icon-link");
    if (link) show(link);
  });
  document.addEventListener("mouseout", function(e) {
    var link = e.target.closest && e.target.closest(".home-category-band .category-icon-link");
    if (link && (!e.relatedTarget || !link.contains(e.relatedTarget))) hide(link);
  });
  document.addEventListener("focusin", function(e) {
    var link = e.target.closest && e.target.closest(".home-category-band .category-icon-link");
    if (link) show(link);
  });
  document.addEventListener("focusout", function(e) {
    var link = e.target.closest && e.target.closest(".home-category-band .category-icon-link");
    if (link && (!e.relatedTarget || !link.contains(e.relatedTarget))) hide(link);
  });
  document.addEventListener("keydown", function(e) {
    if (e.key === "Escape") hide();
  });
  window.addEventListener("scroll", function() {
    if (active) pos(active, document.getElementById("category-tooltip"));
  }, { passive: true, capture: true });
  window.addEventListener("resize", function() {
    updateAll();
    if (active) pos(active, document.getElementById("category-tooltip"));
  });
  window.addEventListener("load", updateAll);
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(updateAll);
  }
  document.body.addEventListener("htmx:afterSettle", updateAll);

  updateAll();
  getTip();
})();

document.addEventListener("click", function (event) {
  var control = event.target.closest && event.target.closest("[data-listing-photo-control]");
  if (!control) return;
  var gallery = control.closest(".listing-card-photo-gallery");
  var track = gallery && gallery.querySelector("[data-listing-photo-track]");
  if (!track) return;
  event.preventDefault();
  event.stopPropagation();
  var direction = Number(control.dataset.photoStep) || 1;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  track.scrollBy({ left: direction * track.clientWidth, behavior: reduceMotion ? "auto" : "smooth" });
});

document.addEventListener("keydown", function (event) {
  var track = event.target.closest && event.target.closest("[data-listing-photo-track]");
  if (!track || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
  event.preventDefault();
  var direction = event.key === "ArrowRight" ? 1 : -1;
  track.scrollBy({ left: direction * track.clientWidth, behavior: "smooth" });
});

document.querySelectorAll(".gv-auth-toast").forEach(function (toast) {
  window.setTimeout(function () {
    toast.classList.add("is-dismissed");
    window.setTimeout(function () { toast.remove(); }, 250);
  }, 10000);
});


// ─── Searchable Select Box for Category Filter ────────────────────────────────
function initCategorySearchableSelect() {
  var container = document.getElementById("category-searchable-box");
  if (!container || container.__searchableInitialized) return;
  container.__searchableInitialized = true;

  var select = document.getElementById("category-filter-select");
  var input = document.getElementById("category-searchable-input");
  var clearBtn = document.getElementById("category-clear-btn");
  var toggleBtn = document.getElementById("category-toggle-btn");
  var dropdown = document.getElementById("category-dropdown-list");
  var iconSpan = document.getElementById("category-input-icon");
  var form = container.closest("form");

  if (!select || !input || !dropdown) return;

  var items = [];
  var optElements = Array.from(select.querySelectorAll("option"));
  optElements.forEach(function (opt) {
    var parentOptGroup = opt.closest("optgroup");
    var parentName = opt.getAttribute("data-parent") || (parentOptGroup ? parentOptGroup.label : "");
    items.push({
      value: opt.value,
      name: opt.textContent.trim(),
      icon: opt.getAttribute("data-icon") || (opt.value ? "🏷️" : "🛍️"),
      parent: parentName,
      isAll: !opt.value,
    });
  });

  var activeIndex = -1;
  var isOpen = false;

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, function (m) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m];
    });
  }

  function highlightMatches(text, query) {
    if (!query) return escapeHtml(text);
    var escapedQuery = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    var regex = new RegExp("(" + escapedQuery + ")", "gi");
    var parts = text.split(regex);
    return parts
      .map(function (part) {
        return regex.test(part)
          ? '<mark class="searchable-match">' + escapeHtml(part) + "</mark>"
          : escapeHtml(part);
      })
      .join("");
  }

  function filterItems(query) {
    var q = query.trim().toLowerCase();
    if (!q) return items;

    var matches = [];
    items.forEach(function (item) {
      if (item.isAll) return;
      var nameLower = item.name.toLowerCase();
      var parentLower = item.parent ? item.parent.toLowerCase() : "";

      var score = -1;
      if (nameLower.startsWith(q)) {
        score = 100 - nameLower.indexOf(q);
      } else if (nameLower.indexOf(" " + q) !== -1) {
        score = 80;
      } else if (nameLower.indexOf(q) !== -1) {
        score = 60;
      } else if (parentLower.startsWith(q)) {
        score = 50;
      } else if (parentLower.indexOf(q) !== -1) {
        score = 40;
      }

      if (score > 0) {
        matches.push({ item: item, score: score });
      }
    });

    matches.sort(function (a, b) { return b.score - a.score; });
    return matches.map(function (m) { return m.item; });
  }

  function renderDropdown(filteredItems, query) {
    dropdown.innerHTML = "";
    activeIndex = -1;

    if (!filteredItems.length) {
      var empty = document.createElement("div");
      empty.className = "searchable-select-empty";
      empty.innerHTML = 'No categories found for "<strong>' + escapeHtml(query) + '</strong>"';
      dropdown.appendChild(empty);
      return;
    }

    var currentVal = select.value;

    filteredItems.forEach(function (cat, index) {
      var optionBtn = document.createElement("button");
      optionBtn.type = "button";
      optionBtn.className = "searchable-select-option" + (cat.value === currentVal ? " is-selected" : "");
      optionBtn.setAttribute("role", "option");
      optionBtn.setAttribute("data-value", cat.value);
      optionBtn.setAttribute("data-index", index);
      optionBtn.setAttribute("aria-selected", cat.value === currentVal ? "true" : "false");

      var highlightedName = highlightMatches(cat.name, query);
      var highlightedParent = cat.parent ? highlightMatches(cat.parent, query) : "";

      var html = '<span class="searchable-option-main">' +
        '<span class="searchable-option-icon" aria-hidden="true">' + cat.icon + "</span>" +
        '<span class="searchable-option-label">' + highlightedName + "</span>" +
        "</span>";
      if (cat.parent) {
        html += '<span class="searchable-option-sub-badge">' + highlightedParent + "</span>";
      }
      if (cat.value === currentVal) {
        html += '<span class="searchable-select-check" aria-hidden="true">✓</span>';
      }

      optionBtn.innerHTML = html;

      optionBtn.addEventListener("mousedown", function (e) {
        e.preventDefault();
        selectItem(cat);
      });

      optionBtn.addEventListener("mouseenter", function () {
        setActiveIndex(index);
      });

      dropdown.appendChild(optionBtn);
    });
  }

  function setActiveIndex(index) {
    var options = dropdown.querySelectorAll(".searchable-select-option");
    options.forEach(function (opt, idx) {
      if (idx === index) {
        opt.classList.add("is-focused");
        opt.scrollIntoView({ block: "nearest" });
      } else {
        opt.classList.remove("is-focused");
      }
    });
    activeIndex = index;
  }

  function openDropdown() {
    if (isOpen) return;
    isOpen = true;
    container.classList.add("is-open");
    dropdown.hidden = false;
    input.setAttribute("aria-expanded", "true");
    var currentQuery = input.value.trim();
    var selectedItem = items.find(function (i) { return i.value === select.value; });
    var queryToUse = (selectedItem && selectedItem.name === currentQuery) ? "" : currentQuery;
    var filtered = filterItems(queryToUse);
    renderDropdown(filtered, queryToUse);

    if (select.value) {
      var idx = filtered.findIndex(function (i) { return i.value === select.value; });
      if (idx !== -1) setActiveIndex(idx);
    }
  }

  function closeDropdown(restoreText) {
    if (!isOpen) return;
    isOpen = false;
    container.classList.remove("is-open");
    dropdown.hidden = true;
    input.setAttribute("aria-expanded", "false");
    activeIndex = -1;

    if (restoreText) {
      var selectedItem = items.find(function (i) { return i.value === select.value; });
      if (selectedItem && !selectedItem.isAll) {
        input.value = selectedItem.name;
        if (iconSpan) iconSpan.textContent = selectedItem.icon;
        if (clearBtn) clearBtn.hidden = false;
      } else {
        input.value = "";
        input.placeholder = "All categories";
        if (iconSpan) iconSpan.textContent = "🛍️";
        if (clearBtn) clearBtn.hidden = true;
      }
    }
  }

  function selectItem(cat) {
    select.value = cat.value;
    if (cat.isAll) {
      input.value = "";
      input.placeholder = "All categories";
      if (iconSpan) iconSpan.textContent = "🛍️";
      if (clearBtn) clearBtn.hidden = true;
    } else {
      input.value = cat.name;
      if (iconSpan) iconSpan.textContent = cat.icon;
      if (clearBtn) clearBtn.hidden = false;
    }
    closeDropdown(false);
    input.focus();
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  input.addEventListener("input", function () {
    if (!isOpen) openDropdown();
    var query = input.value;
    var filtered = filterItems(query);
    renderDropdown(filtered, query);
    if (clearBtn) clearBtn.hidden = !query && !select.value;
  });

  input.addEventListener("focus", function () {
    openDropdown();
    input.select();
  });

  input.addEventListener("keydown", function (e) {
    var options = dropdown.querySelectorAll(".searchable-select-option");
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!isOpen) {
        openDropdown();
      } else if (options.length > 0) {
        var nextIdx = activeIndex < options.length - 1 ? activeIndex + 1 : 0;
        setActiveIndex(nextIdx);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!isOpen) {
        openDropdown();
      } else if (options.length > 0) {
        var prevIdx = activeIndex > 0 ? activeIndex - 1 : options.length - 1;
        setActiveIndex(prevIdx);
      }
    } else if (e.key === "Enter") {
      if (isOpen && activeIndex >= 0 && options[activeIndex]) {
        e.preventDefault();
        var val = options[activeIndex].getAttribute("data-value");
        var found = items.find(function (i) { return i.value === val; });
        if (found) selectItem(found);
      } else if (isOpen && options.length > 0) {
        e.preventDefault();
        var firstVal = options[0].getAttribute("data-value");
        var firstMatch = items.find(function (i) { return i.value === firstVal; });
        if (firstMatch) selectItem(firstMatch);
      }
    } else if (e.key === "Escape") {
      closeDropdown(true);
    } else if (e.key === "Tab") {
      closeDropdown(true);
    }
  });

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function (e) {
      e.preventDefault();
      if (isOpen) {
        closeDropdown(true);
      } else {
        openDropdown();
        input.focus();
      }
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", function (e) {
      e.preventDefault();
      select.value = "";
      input.value = "";
      input.placeholder = "All categories";
      if (iconSpan) iconSpan.textContent = "🛍️";
      clearBtn.hidden = true;
      if (isOpen) {
        var filtered = filterItems("");
        renderDropdown(filtered, "");
      }
      input.focus();
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  document.addEventListener("click", function (e) {
    if (!container.contains(e.target)) {
      closeDropdown(true);
    }
  });

  if (form) {
    form.addEventListener("reset", function () {
      window.setTimeout(function () {
        select.value = "";
        input.value = "";
        if (iconSpan) iconSpan.textContent = "🛍️";
        if (clearBtn) clearBtn.hidden = true;
        closeDropdown(false);
      }, 0);
    });
  }

  var initSelected = items.find(function (i) { return i.value === select.value; });
  if (initSelected && !initSelected.isAll) {
    input.value = initSelected.name;
    if (iconSpan) iconSpan.textContent = initSelected.icon;
    if (clearBtn) clearBtn.hidden = false;
  }
}

if (document.readyState !== "loading") {
  initCategorySearchableSelect();
} else {
  document.addEventListener("DOMContentLoaded", initCategorySearchableSelect);
}
document.body && document.body.addEventListener("htmx:afterSettle", initCategorySearchableSelect);

// Listing-card save and sold feedback animations.
var pendingFavoriteListing = null;
document.addEventListener("click", function (event) {
  var heart = event.target.closest && event.target.closest(".listing-card-heart");
  if (!heart) return;
  event.stopPropagation();
  var form = heart.closest("[data-listing-favorite]");
  if (form && heart.dataset.favorite !== "true") pendingFavoriteListing = form.dataset.listingFavorite;
});
document.body && document.body.addEventListener("htmx:afterSwap", function (event) {
  if (!pendingFavoriteListing) return;
  var form = document.querySelector("[data-listing-favorite='" + pendingFavoriteListing + "']");
  if (!form) return;
  var heart = form.querySelector(".listing-card-heart[data-favorite='true']");
  if (!heart) return;
  pendingFavoriteListing = null;
  heart.classList.remove("is-popping");
  void heart.offsetWidth;
  heart.classList.add("is-popping");
  heart.addEventListener("animationend", function () { heart.classList.remove("is-popping"); }, { once: true });
});
document.addEventListener("submit", function (event) {
  var form = event.target.closest && event.target.closest("[data-mark-listing-sold]");
  if (!form) return;
  try { sessionStorage.setItem("gv-sold-listing-animation", form.dataset.markListingSold); } catch (_) {}
});
function animateNewlySoldListing() {
  try {
    var id = sessionStorage.getItem("gv-sold-listing-animation");
    if (!id) return;
    sessionStorage.removeItem("gv-sold-listing-animation");
    var photo = document.querySelector("[data-sold-listing='" + id + "']");
    var stamp = photo && photo.querySelector(".listing-card-sold-stamp");
    if (stamp) stamp.classList.add("is-dropping");
  } catch (_) {}
}
if (document.readyState !== "loading") animateNewlySoldListing();
else document.addEventListener("DOMContentLoaded", animateNewlySoldListing);



// ─── Favorite Save/Unsave Toast Notification ──────────────────────────────────
(function initFavoriteToast() {
  var toastTimer = null;

  function showFavoriteToast(message) {
    var toast = document.getElementById("gv-toast");
    var textEl = document.getElementById("gv-toast-text");
    if (!toast || !textEl) return;

    if (toastTimer) {
      clearTimeout(toastTimer);
      toastTimer = null;
    }

    textEl.textContent = message;
    toast.classList.add("is-visible");

    toastTimer = setTimeout(function () {
      toast.classList.remove("is-visible");
      toastTimer = null;
    }, 1800);
  }

  // HTMX Favorite Toggle Handler (listing grids, browse, categories, favourites)
  document.body && document.body.addEventListener("htmx:afterRequest", function (event) {
    if (!event.detail || !event.detail.successful) return;

    var path = (event.detail.pathInfo && event.detail.pathInfo.requestPath) ||
               (event.detail.requestConfig && event.detail.requestConfig.path) ||
               (event.detail.elt && (event.detail.elt.getAttribute("action") || event.detail.elt.getAttribute("hx-post"))) ||
               (event.detail.xhr && event.detail.xhr.responseURL) || "";

    if (path.indexOf("/favorite/") === -1) return;

    var responseText = (event.detail.xhr && event.detail.xhr.responseText) || "";
    if (responseText.indexOf("Remove from fav") !== -1 || responseText.indexOf("#dc2626") !== -1) {
      showFavoriteToast("Item saved");
    } else if (responseText.indexOf("Add to fav") !== -1 || responseText.indexOf("#64748b") !== -1) {
      showFavoriteToast("Removed from saved");
    }
  });

  // Non-HTMX form submission handler (e.g. standard POST on listing detail page)
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || !form.action || form.action.indexOf("/favorite/") === -1) return;
    if (form.hasAttribute("hx-post") || form.hasAttribute("hx-get")) return;

    var btn = form.querySelector('button[aria-label*="fav"]');
    if (btn) {
      var label = btn.getAttribute("aria-label") || "";
      if (label.indexOf("Add to") !== -1) {
        try { sessionStorage.setItem("gv_favorite_toast", "Item saved"); } catch (e) {}
      } else if (label.indexOf("Remove from") !== -1) {
        try { sessionStorage.setItem("gv_favorite_toast", "Removed from saved"); } catch (e) {}
      }
    }
  });

  // Check for pending toast on redirected page load
  try {
    var pendingToast = sessionStorage.getItem("gv_favorite_toast");
    if (pendingToast) {
      sessionStorage.removeItem("gv_favorite_toast");
      showFavoriteToast(pendingToast);
    }
  } catch (e) {}
})();
