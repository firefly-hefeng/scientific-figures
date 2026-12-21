# Source from any directory. Only explicit plots receive this theme.
figure_style <- function(path) {
  style <- jsonlite::read_json(path, simplifyVector = TRUE)
  if (length(style$font) != 1 || !style$font %in% systemfonts::system_fonts()$family)
    stop("Use an installed font family in studio.py --style-out")
  fields <- c(style$sizes[c("readout", "label", "heading", "panel")],
              style[c("axis_pt", "point_pt", "cap_pt")])
  positive <- function(x) is.numeric(x) && length(x) == 1 && is.finite(x) && x > 0
  if (length(fields) != 7 || !all(vapply(fields, positive, logical(1))))
    stop("Missing or invalid physical dimensions")
  mono <- is.null(style$palette)
  if (!"palette" %in% names(style) ||
      (mono && (!identical(style$card, "#000000") || !is.null(style$colors) ||
                !is.null(style$color_key_sha256))) ||
      (!mono && length(style$palette) != 1) || !length(style$card) ||
      !all(grepl("^#[A-F0-9]{6}$", style$card)) || anyDuplicated(style$card))
    stop("Use the colours recorded by studio.py")
  if (!is.null(style$colors)) {
    inks <- unlist(style$colors)
    keys <- names(inks)
    if (!length(inks) || is.null(keys) || any(!nzchar(keys) | keys != trimws(keys)) ||
        anyDuplicated(keys) || anyDuplicated(inks) || !all(inks %in% style$card))
      stop("Use distinct named inks from the project selection")
    style$colors <- inks
  }
  style
}

figure_colours <- function(style, groups, swatches = NULL) {
  keys <- unique(as.character(groups))
  if (!length(keys) || anyNA(keys) || any(!nzchar(keys))) stop("Supply nonempty group names")
  if (!is.null(style$colors)) {
    if (!is.null(swatches)) stop("Do not override a project colour map")
    if (!all(keys %in% names(style$colors))) stop("Supply a --color-map covering every plotted group")
    inks <- style$colors[keys]
  } else {
    # A typography-only style supplies one black ink. Named cards remain selection pools.
    if (is.null(swatches) && (is.null(style$palette) || startsWith(style$palette, "#")))
      swatches <- style$card
    if (!is.character(swatches) || length(swatches) != length(keys) || !is.null(names(swatches)))
      stop("Supply one unnamed selected swatch per group in first appearance order")
    inks <- stats::setNames(toupper(swatches), keys)
  }
  if (anyNA(inks) || anyDuplicated(inks) || !all(inks %in% style$card))
    stop("Every plotted group needs a distinct selected ink")
  inks
}

# Choose black or white from each actual fill, including derived matrix levels.
figure_foreground <- function(fills) {
  rgb <- grDevices::col2rgb(fills) / 255
  lum <- c(.2126, .7152, .0722) %*% ifelse(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)^2.4)
  ifelse(c(lum) < sqrt(.0525) - .05, "#FFFFFF", "#000000")
}

# Solid trajectories on white. Explicit grouping keeps the black underlay
# from joining separate series when its fixed colour replaces the mapping.
figure_lines <- function(style, mapping, data = NULL) {
  if (is.null(mapping$group) || is.null(mapping$colour) ||
      !all(names(mapping) %in% c("x", "y", "group", "colour")))
    stop("Map group and colour explicitly, with optional x and y, in figure_lines()")
  unit <- style$axis_pt / (.75 * ggplot2::.pt)
  core <- 1.5 * unit
  outer <- core + 2 * unit
  key <- function(data, params, size) {
    edge <- data
    edge$colour <- "black"
    edge$linewidth <- outer
    grid::grobTree(ggplot2::draw_key_path(edge, params, size),
                   ggplot2::draw_key_path(data, params, size))
  }
  list(
    ggplot2::geom_line(mapping, data, colour = "black", linewidth = outer, alpha = 1,
                       linetype = "solid", lineend = "round", show.legend = FALSE),
    ggplot2::geom_line(mapping, data, linewidth = core, alpha = 1,
                       linetype = "solid", lineend = "round", key_glyph = key))
}

figure_theme <- function(style, angle = 0) {
  if (!is.numeric(angle) || length(angle) != 1 || !is.finite(angle) || abs(angle) > 90)
    stop("Choose an x-axis text angle between -90 and 90 degrees")
  sizes <- style$sizes
  # R's line width unit is 1/96 inch, ggplot supplies multiples of .pt per mm.
  line <- style$axis_pt / (.75 * ggplot2::.pt)
  theme <- ggplot2::theme_classic(base_family = style$font, base_size = sizes$heading) +
    ggplot2::theme(
      axis.line = ggplot2::element_line(linewidth = line),
      axis.ticks = ggplot2::element_line(linewidth = .93 * line),
      axis.ticks.length = grid::unit(1, "mm"),
      axis.text = ggplot2::element_text(colour = "black", size = sizes$label),
      axis.title = ggplot2::element_text(size = sizes$heading),
      plot.tag = ggplot2::element_text(size = sizes$panel, face = "bold"),
      plot.margin = ggplot2::margin(1.8, 2, 1.3, 1.5, unit = "mm"),
      strip.background = ggplot2::element_blank(),
      strip.text = ggplot2::element_text(size = sizes$heading, face = "bold"),
      legend.position = "top", legend.key.size = grid::unit(4, "mm"),
      legend.margin = ggplot2::margin(0, 0, 0, 0), legend.box.spacing = grid::unit(1, "mm"),
      legend.text = ggplot2::element_text(size = sizes$label),
      legend.title = ggplot2::element_text(size = sizes$heading))
  if (angle != 0) theme <- theme + ggplot2::theme(
    axis.text.x.bottom = ggplot2::element_text(angle = angle, hjust = as.numeric(angle > 0),
                                               vjust = if (abs(angle) == 90) .5 else 1))
  theme
}

# geom_text has its own font and uses mm even when the theme specifies points.
figure_text <- function(style, ..., role = "label") {
  if (!role %in% names(style$sizes)) stop("Unknown text role")
  ggplot2::geom_text(..., family = style$font, size = style$sizes[[role]] / ggplot2::.pt)
}

figure_export <- function(plot, style, out, width, height, labels, evidence) {
  if (!inherits(plot, "ggplot") || !is.numeric(width) || !is.numeric(height) ||
      length(width) != 1 || length(height) != 1 || !all(is.finite(c(width, height))) ||
      min(width, height) <= 0 || length(out) != 1 || is.na(out) || !nzchar(trimws(out)) ||
      !is.character(labels) || !length(labels) || anyNA(labels) || any(!nzchar(labels)) ||
      missing(evidence)) stop("Supply a ggplot, physical size in mm, label list and readings")
  if (!capabilities("cairo")) stop("Need cairo_pdf for an embedded-font PDF")
  if (file.exists(out) && (!dir.exists(out) || length(list.files(out, all.files = TRUE, no.. = TRUE))))
    stop("Use a new or empty output directory")
  for (dir in c("figures", "lab-notebook", "layers"))
    if (!dir.create(file.path(out, dir), recursive = TRUE)) stop("Cannot create output directory")
  packages <- c("ggplot2", "jsonlite", "svglite", "systemfonts")
  versions <- vapply(packages, function(pkg) as.character(utils::packageVersion(pkg)), "")
  chart <- list(width = width, height = height, labels = labels, evidence = evidence,
                draw = function() print(plot))
  previous <- ggplot2::last_plot()
  active <- grDevices::dev.cur()
  on.exit({
    ggplot2::set_last_plot(previous)
    if (active > 1L && active != grDevices::dev.cur()) grDevices::dev.set(active)
  })
  .figure_devices(chart, style, out, versions)
}

.figure_devices <- function(chart, style, out, versions, tints = list()) {
  # Cairo uses whole points. Use one physical canvas for both devices.
  mm <- c(chart$width, chart$height)
  pt <- round(mm * 72 / 25.4)
  inches <- (pt + 1e-6) / 72
  if (!all(is.finite(pt) & pt > 0) || !length(chart$labels)) stop("Invalid plot plan")
  glyphs <- unique(strsplit(paste(chart$labels, collapse = ""), "")[[1]])
  absent <- systemfonts::glyph_info(glyphs, family = style$font)$index == 0
  if (any(absent)) stop("Missing glyphs in ", style$font, ": ", paste(glyphs[absent], collapse = ""))
  save_json <- function(object, name) jsonlite::write_json(object, file.path(out, "lab-notebook", name),
      auto_unbox = TRUE, digits = NA, pretty = TRUE, na = "null", null = "null")
  save_json(list(labels = I(unname(chart$labels)), font = style$font, pt = pt, tints = tints,
                 colors = as.list(style$colors), color_key_sha256 = style$color_key_sha256,
                 palette = style$palette, card = I(unname(style$card)), requested_mm = mm,
                 versions = as.list(versions), R = R.version.string), "plan.json")
  save_json(chart$evidence, "readings.json")
  # Reuse the same stochastic layout on both devices, preserving caller state.
  seed <- get0(".Random.seed", envir = .GlobalEnv, inherits = FALSE)
  on.exit({
    if (!is.null(seed)) assign(".Random.seed", seed, envir = .GlobalEnv)
    else if (exists(".Random.seed", envir = .GlobalEnv, inherits = FALSE))
      rm(".Random.seed", envir = .GlobalEnv)
  })
  draw <- function() {
    on.exit(grDevices::dev.off())
    set.seed(1)
    chart$draw()
  }
  svglite::svglite(file.path(out, "layers", "plot.svg"), width = inches[1], height = inches[2],
                   fix_text_size = FALSE)
  draw()
  grDevices::cairo_pdf(file.path(out, "layers", "plot.pdf"), width = inches[1], height = inches[2],
                       family = style$font)
  draw()
}
