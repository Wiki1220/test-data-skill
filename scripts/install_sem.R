options(repos = c(CRAN = "https://cloud.r-project.org"))

packages <- c("jsonlite", "lavaan", "semTools", "simsem", "psych")
installed <- rownames(installed.packages())
missing <- setdiff(packages, installed)

if (length(missing) > 0) {
  install.packages(
    missing,
    dependencies = c("Depends", "Imports", "LinkingTo")
  )
}

cat("SEM toolchain ready\n")
