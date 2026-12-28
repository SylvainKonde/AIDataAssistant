.pragma library

// AI Data Assistant - Préparation des données des graphiques.
// Fonctions pures : aucune agrégation, aucun tri, aucun NULL remplacé par 0.

var MAX_BARS = 30
var MAX_SLICES = 8

function isNull(v) {
    return v === null || v === undefined
}

// Nombre, ou texte décimal strict (les SUM/AVG arrivent en texte).
// « 007 », « 1e5 », « 12 € » et les booléens ne sont pas des nombres.
function toNumber(v) {
    var n
    if (typeof v === "number")
        n = v
    else if (typeof v === "string" && /^-?(0|[1-9]\d*)(\.\d+)?$/.test(v))
        n = Number(v)
    else
        return null
    return isFinite(n) && Math.abs(n) <= 9007199254740991 ? n : null
}

function hasResult(result) {
    return !isNull(result) && result.success === true
}

function columnNames(result) {
    var out = []
    if (hasResult(result) && result.columns) {
        for (var i = 0; i < result.columns.length; ++i)
            out.push(String(result.columns[i]))
    }
    return out
}

function numericColumns(result) {
    var names = columnNames(result)
    var rows = hasResult(result) && result.rows ? result.rows : []
    return names.filter(function (name) {
        var found = false
        for (var i = 0; i < rows.length; ++i) {
            var v = rows[i][name]
            if (isNull(v))
                continue
            if (toNumber(v) === null)
                return false
            found = true
        }
        return found
    })
}

function looksLikeId(name) {
    return /^id$|^id_|_id$|[a-z]Id$/.test(name)
}

function defaultAxes(result) {
    var names = columnNames(result)
    var numeric = numericColumns(result)
    var preferred = numeric.filter(function (n) { return !looksLikeId(n) })
    var y = preferred.length ? preferred[0] : (numeric.length ? numeric[0] : "")
    var others = names.filter(function (n) { return n !== y })
    var text = others.filter(function (n) { return numeric.indexOf(n) < 0 })
    return { x: text.length ? text[0] : (others.length ? others[0] : ""), y: y }
}

function failure(message) {
    return { ok: false, message: message, points: [], total: 0, warnings: [] }
}

function hasCutCell(result, column) {
    var cells = result.truncatedCells || []
    for (var i = 0; i < cells.length; ++i) {
        if (cells[i].column === column)
            return true
    }
    return false
}

// type : "bar" | "line" | "pie".
// Retourne { ok, message, points: [{label, value, raw}], total, warnings }.
// value vaut null quand la donnée est NULL.
function build(result, type, x, y) {
    if (!hasResult(result))
        return failure("Aucun résultat à représenter.")
    var rows = result.rows || []
    if (rows.length === 0)
        return failure("La requête n'a retourné aucune ligne.")
    var names = columnNames(result)
    if (names.length < 2)
        return failure("Il faut au moins deux colonnes : des catégories et des valeurs.")
    var numeric = numericColumns(result)
    if (numeric.length === 0)
        return failure("Aucune colonne numérique : aucun graphique n'est possible.")
    if (names.indexOf(x) < 0 || names.indexOf(y) < 0)
        return failure("Choisissez les colonnes des deux axes.")
    if (x === y)
        return failure("Choisissez deux colonnes différentes.")
    if (numeric.indexOf(y) < 0)
        return failure("La colonne « " + y + " » n'est pas numérique.")
    if (type === "bar" && rows.length > MAX_BARS)
        return failure("Trop de lignes pour un graphique en barres (" + rows.length
                       + ", maximum " + MAX_BARS + ").")

    var points = [], nulls = 0, total = 0, negative = false, duplicate = false
    var seen = Object.create(null)
    for (var i = 0; i < rows.length; ++i) {
        var raw = rows[i][y]
        var value = isNull(raw) ? null : toNumber(raw)
        var label = isNull(rows[i][x]) ? "(NULL)" : String(rows[i][x])
        if (value === null) {
            nulls += 1
        } else {
            total += value
            negative = negative || value < 0
        }
        duplicate = duplicate || seen[label] === true
        seen[label] = true
        points.push({ label: label, value: value, raw: value === null ? "NULL" : String(raw) })
    }
    if (nulls === points.length)
        return failure("La colonne « " + y + " » ne contient que des NULL.")

    var cutLabels = hasCutCell(result, x)
    if (type === "pie") {
        if (result.truncated === true)
            return failure("Résultat tronqué : des proportions seraient trompeuses.")
        if (nulls > 0)
            return failure("Des valeurs sont NULL : le total et les proportions sont inconnus.")
        if (negative)
            return failure("Un diagramme circulaire ne peut pas représenter des valeurs négatives.")
        if (!(total > 0) || !isFinite(total))
            return failure("Le total est nul : aucune proportion à calculer.")
        if (points.length > MAX_SLICES)
            return failure("Trop de catégories pour un diagramme circulaire (" + points.length
                           + ", maximum " + MAX_SLICES + ").")
        if (cutLabels)
            return failure("Des catégories sont tronquées : elles ne sont pas identifiables.")
        if (duplicate)
            return failure("Des catégories sont répétées. Demandez un total par catégorie.")
    }

    var warnings = []
    if (result.truncated === true)
        warnings.push("Résultat tronqué : le graphique ne porte que sur les "
                      + rows.length + " lignes reçues.")
    if (cutLabels)
        warnings.push("Certaines étiquettes sont tronquées.")
    if (nulls > 0)
        warnings.push(nulls + " valeur(s) NULL non représentée(s), jamais remplacée(s) par 0.")
    return { ok: true, message: "", points: points, total: total, warnings: warnings }
}
