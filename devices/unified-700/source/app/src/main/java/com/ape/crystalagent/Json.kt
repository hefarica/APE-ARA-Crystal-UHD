package com.ape.crystalagent

import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.nio.charset.StandardCharsets
import java.security.MessageDigest

/**
 * JSON estricto + serializador canónico compartido.
 *
 * POR QUÉ ESTÁ AQUÍ Y NO DENTRO DE CADA MÓDULO
 * --------------------------------------------
 * `HomologationValidator` ya traía un parser estricto y un serializador canónico
 * escrito a mano para replicar `json.dumps(sort_keys=True, separators=(',',':'),
 * ensure_ascii=False)`. La APK 700 necesita exactamente el mismo algoritmo para
 * (a) validar el asset `quality-master.json` contra su `self_sha256` y (b) recalcular
 * los digests de la directiva del cerebro con la misma semántica que el Python del
 * VPS (`server/quality_brain.py`, `server/brain_advice.py`).
 *
 * Dos copias del mismo algoritmo serían dos verdades: la primera que divergiera
 * haría fallar una verificación sin que nadie supiera cuál es la buena. Por eso el
 * parser y el canónico viven aquí y `HomologationValidator` los reutiliza (no se
 * añade nada nuevo al árbol: se extrae lo que ya existía).
 *
 * Reglas (idénticas a las del validador original):
 *  - UTF-8 estricto (se rechaza lo mal formado; no se sustituye).
 *  - Sin claves duplicadas, profundidad máxima, sin contenido extra al final.
 *  - Canónico: claves ordenadas por punto de código, separadores compactos,
 *    escapes de control idénticos a los de `json.dumps`, sin espacios.
 *  - Los números se emiten con el texto original del JSON (no se reformatean),
 *    que es lo que hace Python al serializar un int/float ya parseado.
 */
sealed class Json {
    data class Obj(val entries: List<Pair<String, Json>>) : Json()
    data class Arr(val items: List<Json>) : Json()
    data class Str(val value: String) : Json()
    data class Num(val raw: String) : Json()
    data class Bool(val value: Boolean) : Json()
    object Null : Json()

    fun asObject(): Obj? = this as? Obj
    fun asArray(): List<Json>? = (this as? Arr)?.items
    fun asString(): String? = (this as? Str)?.value
    fun asBoolean(): Boolean? = (this as? Bool)?.value

    /** Entero exacto, o null. Nunca trunca un decimal: `1.5` no es `1`. */
    fun asInt(): Int? {
        val raw = (this as? Num)?.raw ?: return null
        if (raw.contains('.') || raw.contains('e') || raw.contains('E')) return null
        return raw.toIntOrNull()
    }

    fun asLong(): Long? {
        val raw = (this as? Num)?.raw ?: return null
        if (raw.contains('.') || raw.contains('e') || raw.contains('E')) return null
        return raw.toLongOrNull()
    }

    fun asDouble(): Double? = (this as? Num)?.raw?.toDoubleOrNull()

    /** Miembro por clave; la primera aparición gana (el parser ya rechaza duplicados). */
    fun member(key: String): Json? =
        (this as? Obj)?.entries?.firstOrNull { it.first == key }?.second

    companion object {
        fun of(value: String): Json = Str(value)
        fun of(value: Int): Json = Num(value.toString())
        fun of(value: Long): Json = Num(value.toString())
        fun of(value: Boolean): Json = Bool(value)

        fun objectOf(vararg pairs: Pair<String, Json>): Obj = Obj(pairs.toList())

        /** Construye un objeto desde un mapa de Kotlin (las claves se ordenan al serializar). */
        fun fromMap(map: Map<String, Json>): Obj =
            Obj(map.entries.map { it.key to it.value })
    }
}

class JsonParseException(message: String) : Exception(message)

class StrictJsonParser(private val text: String) {
    private var pos = 0

    fun parse(): Json {
        skip()
        val value = value(0)
        skip()
        if (pos != text.length) throw JsonParseException("contenido extra al final")
        return value
    }

    private fun value(depth: Int): Json {
        if (depth > MAX_DEPTH) throw JsonParseException("profundidad máxima")
        if (pos >= text.length) throw JsonParseException("fin inesperado")
        return when (val c = text[pos]) {
            '{' -> obj(depth + 1)
            '[' -> array(depth + 1)
            '"' -> Json.Str(string())
            't' -> { literal("true"); Json.Bool(true) }
            'f' -> { literal("false"); Json.Bool(false) }
            'n' -> { literal("null"); Json.Null }
            '-', in '0'..'9' -> number()
            else -> throw JsonParseException(
                "carácter inesperado '${if (c.code < 32) "\\u%04x".format(c.code) else c}'")
        }
    }

    private fun obj(depth: Int): Json.Obj {
        expect('{'); skip()
        if (consume('}')) return Json.Obj(emptyList())
        val entries = ArrayList<Pair<String, Json>>()
        val keys = HashSet<String>()
        while (true) {
            skip()
            if (pos >= text.length || text[pos] != '"') throw JsonParseException("clave no es string")
            val key = string()
            if (!keys.add(key)) throw JsonParseException("clave duplicada: $key")
            skip(); expect(':'); skip()
            entries.add(key to value(depth + 1))
            skip()
            when {
                consume('}') -> break
                consume(',') -> continue
                else -> throw JsonParseException("falta ',' o '}'")
            }
        }
        return Json.Obj(entries)
    }

    private fun array(depth: Int): Json.Arr {
        expect('['); skip()
        if (consume(']')) return Json.Arr(emptyList())
        val items = ArrayList<Json>()
        while (true) {
            skip()
            items.add(value(depth + 1))
            skip()
            when {
                consume(']') -> break
                consume(',') -> continue
                else -> throw JsonParseException("falta ',' o ']'")
            }
        }
        return Json.Arr(items)
    }

    private fun string(): String {
        expect('"')
        val out = StringBuilder()
        while (pos < text.length) {
            val c = text[pos++]
            when {
                c == '"' -> return out.toString()
                c == '\\' -> {
                    if (pos >= text.length) throw JsonParseException("escape incompleto")
                    when (text[pos++]) {
                        '"' -> out.append('"')
                        '\\' -> out.append('\\')
                        '/' -> out.append('/')
                        'b' -> out.append('\b')
                        'f' -> out.append('\u000C')
                        'n' -> out.append('\n')
                        'r' -> out.append('\r')
                        't' -> out.append('\t')
                        'u' -> {
                            if (pos + 4 > text.length) throw JsonParseException("unicode incompleto")
                            val hex = text.substring(pos, pos + 4)
                            val code = hex.toIntOrNull(16)
                                ?: throw JsonParseException("unicode inválido")
                            out.append(code.toChar())
                            pos += 4
                        }
                        else -> throw JsonParseException("escape inválido")
                    }
                }
                c.code < 0x20 -> throw JsonParseException("control sin escapar en string")
                else -> out.append(c)
            }
        }
        throw JsonParseException("string sin cerrar")
    }

    private fun number(): Json.Num {
        val start = pos
        if (peek() == '-') pos++
        if (pos >= text.length) throw JsonParseException("número incompleto")
        if (text[pos] == '0') {
            pos++
        } else if (text[pos] in '1'..'9') {
            while (pos < text.length && text[pos].isDigit()) pos++
        } else {
            throw JsonParseException("número inválido")
        }
        if (pos < text.length && text[pos] == '.') {
            pos++
            if (pos >= text.length || !text[pos].isDigit()) throw JsonParseException("decimal inválido")
            while (pos < text.length && text[pos].isDigit()) pos++
        }
        if (pos < text.length && (text[pos] == 'e' || text[pos] == 'E')) {
            pos++
            if (pos < text.length && (text[pos] == '+' || text[pos] == '-')) pos++
            if (pos >= text.length || !text[pos].isDigit()) throw JsonParseException("exponente inválido")
            while (pos < text.length && text[pos].isDigit()) pos++
        }
        return Json.Num(text.substring(start, pos))
    }

    private fun literal(lit: String) {
        if (!text.startsWith(lit, pos)) throw JsonParseException("literal inválido")
        pos += lit.length
    }

    private fun expect(c: Char) {
        if (pos >= text.length || text[pos] != c) throw JsonParseException("se esperaba '$c'")
        pos++
    }

    private fun consume(c: Char): Boolean {
        if (pos < text.length && text[pos] == c) { pos++; return true }
        return false
    }

    private fun peek(): Char = if (pos < text.length) text[pos] else '\u0000'

    private fun skip() {
        while (pos < text.length &&
            (text[pos] == ' ' || text[pos] == '\t' || text[pos] == '\n' || text[pos] == '\r')) pos++
    }

    private companion object {
        const val MAX_DEPTH = 64
    }
}

/** Serializador canónico + SHA-256. Misma semántica que `brain_advice.canonical`. */
object CanonicalJson {

    /**
     * Serializa [value] con claves ordenadas y separadores compactos.
     *
     * [blankPaths] permite sustituir por `""` el valor de miembros concretos,
     * identificados por su ruta con puntos (`integrity.self_sha256`,
     * `_meta.integrity.self_sha256`). Es el mismo truco que usan los documentos
     * firmados por hash propio: el hash no puede cubrirse a sí mismo.
     */
    fun write(value: Json?, blankPaths: Set<String> = emptySet()): String {
        val out = StringBuilder()
        writeValue(value, out, "", blankPaths)
        return out.toString()
    }

    fun sha256(text: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(text.toByteArray(StandardCharsets.UTF_8))
        return hex(digest)
    }

    fun sha256(value: Json, blankPaths: Set<String> = emptySet()): String =
        sha256(write(value, blankPaths))

    fun hex(bytes: ByteArray): String {
        val sb = StringBuilder(bytes.size * 2)
        for (b in bytes) sb.append("%02x".format(b))
        return sb.toString()
    }

    private fun writeValue(value: Json?, out: StringBuilder, path: String, blankPaths: Set<String>) {
        when (value) {
            is Json.Obj -> {
                out.append('{')
                val sorted = value.entries.sortedWith { a, b -> compareCodePoints(a.first, b.first) }
                sorted.forEachIndexed { index, (key, child) ->
                    if (index > 0) out.append(',')
                    encodeString(key, out)
                    out.append(':')
                    val childPath = if (path.isEmpty()) key else "$path.$key"
                    if (childPath in blankPaths) out.append("\"\"")
                    else writeValue(child, out, childPath, blankPaths)
                }
                out.append('}')
            }
            is Json.Arr -> {
                out.append('[')
                value.items.forEachIndexed { index, child ->
                    if (index > 0) out.append(',')
                    writeValue(child, out, path, blankPaths)
                }
                out.append(']')
            }
            is Json.Str -> encodeString(value.value, out)
            is Json.Num -> out.append(value.raw)
            is Json.Bool -> out.append(if (value.value) "true" else "false")
            Json.Null -> out.append("null")
            null -> out.append("null")
        }
    }

    /** Orden por punto de código, igual que `sort_keys=True` de Python. */
    fun compareCodePoints(a: String, b: String): Int {
        var ia = 0
        var ib = 0
        while (ia < a.length && ib < b.length) {
            val ca = a.codePointAt(ia)
            val cb = b.codePointAt(ib)
            if (ca != cb) return ca.compareTo(cb)
            ia += Character.charCount(ca)
            ib += Character.charCount(cb)
        }
        return (a.length - ia).compareTo(b.length - ib)
    }

    private fun encodeString(value: String, out: StringBuilder) {
        out.append('"')
        for (c in value) {
            when (c) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                else -> if (c.code < 0x20) out.append("\\u%04x".format(c.code)) else out.append(c)
            }
        }
        out.append('"')
    }
}

/** UTF-8 estricto: devuelve null si el contenido no es UTF-8 válido. */
fun decodeUtf8Strict(bytes: ByteArray): String? = try {
    val decoder = StandardCharsets.UTF_8.newDecoder()
        .onMalformedInput(CodingErrorAction.REPORT)
        .onUnmappableCharacter(CodingErrorAction.REPORT)
    decoder.decode(ByteBuffer.wrap(bytes)).toString()
} catch (_: Exception) {
    null
}

/** Parsea JSON estricto desde bytes UTF-8; null si no es JSON válido. */
fun parseJsonStrict(bytes: ByteArray): Json? {
    val text = decodeUtf8Strict(bytes) ?: return null
    return try {
        StrictJsonParser(text).parse()
    } catch (_: JsonParseException) {
        null
    }
}

