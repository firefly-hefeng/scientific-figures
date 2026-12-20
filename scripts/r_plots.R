# Run through r_plots.py. All paths below are local to the new output directory.
options(warn = 1, device = function(...) svglite::svgstring())
if (.Platform$OS.type == "windows" && !nzchar(Sys.getenv("PROCESSOR_ARCHITECTURE"))) {
    # Some isolated launchers omit this variable, which native packages expect.
    Sys.setenv(PROCESSOR_ARCHITECTURE = switch(R.version$arch, x86_64 = "AMD64",
                                               aarch64 = "ARM64", toupper(R.version$arch)))
}
args <- commandArgs(trailingOnly = TRUE)
base_packages <- c("svglite", "systemfonts", "jsonlite")
specialist <- list(heatmap = "ComplexHeatmap", upset = "ComplexHeatmap",
                   ridge = c("ggplot2", "ggridges"), swarm = c("ggplot2", "ggbeeswarm"),
                   alluvial = c("ggplot2", "ggalluvial"))
probe <- identical(args, "--probe")
if (!probe && (length(args) != 1 || !args %in% names(specialist))) stop("Unknown R chart")
packages <- unique(c(base_packages, unlist(if (probe) specialist else specialist[args])))
versions <- vapply(packages, function(pkg) {
    if (requireNamespace(pkg, quietly = TRUE)) as.character(packageVersion(pkg)) else "missing"
}, character(1))
if (probe) {
    cat(R.version.string, "\nCairo:", capabilities("cairo"), "\n")
    for (pkg in packages) cat(pkg, versions[pkg], "\n")
    quit(status = 0)
}
if (any(versions == "missing")) stop("Missing R package(s): ", paste(names(versions)[versions == "missing"], collapse = ", "))
if (!capabilities("cairo")) stop("Need cairo_pdf for an embedded-font PDF")
cfg <- jsonlite::read_json("code/options.json", simplifyVector = TRUE)
if (!identical(args, cfg$kind)) stop("Chart and options do not match")
source("code/r_style.R", encoding = "UTF-8")
source(file.path("code", cfg$module), encoding = "UTF-8")
data <- read.csv("data/input.csv", colClasses = "character", na.strings = NULL,
                 check.names = FALSE, fileEncoding = "UTF-8", comment.char = "", fill = FALSE)
if (nrow(data) != cfg$rows || !identical(names(data), cfg$columns)) stop("CSV schema changed")
available <- systemfonts::system_fonts()$family
font <- if (is.null(cfg$font)) intersect(c("Arial", "Liberation Sans", "DejaVu Sans"), available)[1] else cfg$font
if (is.na(font) || !font %in% available) stop("Choose an installed sans-serif with --font")
opts <- cfg
opts$font <- font
opts$colors <- unlist(cfg$colors)
opts$color_key_sha256 <- cfg$key_sha256
# Keep [HEX, percentage] recipes as mixed-type arrays during the JSON round trip.
tints <- if (length(cfg$tints)) jsonlite::read_json("code/options.json")$tints else list()
opts$tint <- function(hex, percent) {
    if (opts$strict) return(hex)
    if (!hex %in% c(cfg$card, "#000000") || !percent %in% c(25, 40, 60, 80)) stop("Invalid tint")
    rgb <- (grDevices::col2rgb(hex) * percent + 255 * (100 - percent) + 50) %/% 100
    fill <- grDevices::rgb(rgb[1], rgb[2], rgb[3], maxColorValue = 255)
    tints[[fill]] <<- list(unname(hex), percent)
    fill
}
set.seed(1)
# Measure on a device that can resolve the same system fonts as the final SVG.
measure <- svglite::svgstring()
chart <- get(paste0("make_", args))(data, cfg$unit, cfg$card, opts)
invisible(grDevices::dev.off())
.figure_devices(chart, opts, ".", versions, tints)
