package yjson_codec_integration

import std.collection.*
import std.unittest.*
import std.unittest.testmacro.*
import yjson.*

private class StructuralInt64Codec <: JsonCodec<Int64> {
    public func write(value: Int64, writer: JsonWriter): Unit { writer.writeInt64(value) }
    public func read(reader: JsonReader): Int64 { reader.readInt64() }
}

// A handwritten ordinal codec with the compact V1 entrypoint, but without
// the optional cursor interfaces. Both write paths encode the same ordinal.
private class CompactOrdinalCodec <: GeneratedCodecV1<Int64> & GeneratedCompactWriteCodecV1<Int64> &
    GeneratedCompactArrayListElementCodecV1<Int64> & GeneratedStableCompactWriteCodecV1 {
    private func wireOrdinal(value: Int64): Int64 {
        if (value < 0 || value == Int64.Max) {
            throw JsonException("Ordinal is outside the wire range", code: "ordinal_range")
        }
        value + 1
    }

    public func write(value: Int64, writer: JsonWriter): Unit { writer.writeInt64(wireOrdinal(value)) }
    private func readOrdinal(value: Int64): Int64 {
        if (value <= 0) {
            throw JsonException("Wire ordinal must be positive", code: "ordinal_range")
        }
        value - 1
    }

    public func read(reader: JsonReader): Int64 { readOrdinal(reader.readInt64()) }
    public func readFast(reader: GeneratedSupportV1Reader): Int64 { readOrdinal(reader.readRawInt64()) }
    public func writeDirect(value: Int64, writer: GeneratedSupportV1Writer): Unit { write(value, writer) }
    public func supportsCompactRaw(): Bool { true }
    public func supportsStableCompactWrite(): Bool { true }

    public func writeCompactRaw(value: Int64, writer: GeneratedSupportV1Writer): Unit {
        GeneratedSupportV1.writeRawInt64(writer, wireOrdinal(value))
    }

    public func writeCompactRawArrayList(values: ArrayList<Int64>, writer: GeneratedSupportV1Writer): Unit {
        let state = GeneratedSupportV1.writeState(writer)
        let cursor = GeneratedSupportV1.writeCursor(writer)
        state.enterValue()
        try {
            cursor.writeRawBeginArray()
            for (i in 0..values.size) {
                if (i != 0) { cursor.writeRawByte(b',') }
                state.pushIndex(i)
                try {
                    cursor.writeRawInt64(wireOrdinal(values[i]))
                } finally {
                    state.popPath()
                }
            }
            cursor.writeRawEndArray()
        } finally {
            state.leaveValue()
        }
    }
}

private func encodeDirect<T>(value: T, codec: JsonCodec<T>): String {
    let writer = JsonDirectWriter()
    writeJsonDirectWith(codec, value, writer)
    writer.finishString()
}

@Test
class CollectionCodecPathsTest {
    @TestCase
    func compactOnlyElementPreservesWireFormatAcrossCollectionTargets(): Unit {
        let ordinal = CompactOrdinalCodec()
        let option = JsonCodecs.option(ordinal)
        let array = JsonCodecs.array(ordinal)
        let list = JsonCodecs.arrayList(ordinal)
        let map = JsonCodecs.stringMap(ordinal)
        @Expect(YJson.toJson(Some(6), codec: option), "7")
        @Expect(YJson.fromJson("7", codec: option).getOrThrow(), 6)
        @Expect(YJson.toJson([3, 6], codec: array), "[4,7]")
        @Expect(YJson.fromJson("[4,7]", codec: array)[1], 6)
        @Expect(String.fromUtf8(YJson.toJsonBytes(ArrayList<Int64>([3, 6]), codec: list)), "[4,7]")
        @Expect(YJson.fromJson("[4,7]", codec: list)[0], 3)
        let values = HashMap<String, Int64>()
        values["code"] = 6
        @Expect(YJson.toJson(values, codec: map), "{\"code\":7}")
        @Expect(YJson.fromJson("{\"code\":7}", codec: map)["code"], 6)

        let pretty = JsonWriteOptions.pretty(indent: "  ")
        @Expect(YJson.toJson(Some(6), codec: option, options: pretty), "7")
        @Expect(YJson.toJson([3, 6], codec: array, options: pretty), "[\n  4,\n  7\n]")
        @Expect(YJson.toJson(ArrayList<Int64>([3, 6]), codec: list, options: pretty), "[\n  4,\n  7\n]")
        @Expect(YJson.toJson(values, codec: map, options: pretty), "{\n  \"code\": 7\n}")
        @Expect(YJson.toJson(Array<Int64>(), codec: array, options: pretty), "[]")
        @Expect(YJson.toJson(ArrayList<Int64>(), codec: list, options: pretty), "[]")
        @Expect(YJson.toJson(HashMap<String, Int64>(), codec: map, options: pretty), "{}")
        @Expect(YJson.toJson(Array<Int64>(), codec: array), "[]")
        @Expect(YJson.toJson(ArrayList<Int64>(), codec: list), "[]")
        @Expect(YJson.toJson(HashMap<String, Int64>(), codec: map), "{}")
    }

    @TestCase
    func composedStableCodecCanBeReusedAcrossIndependentWrites(): Unit {
        let ordinal = JsonCodecs.option(CompactOrdinalCodec())
        let sequence = JsonCodecs.arrayList(ordinal)
        let map = JsonCodecs.stringMap(sequence)
        let stable = (map as GeneratedStableCompactWriteCodecV1).getOrThrow()
        let values = HashMap<String, ArrayList<Option<Int64>>>()
        @Assert(stable.supportsStableCompactWrite())
        values["batch"] = ArrayList<Option<Int64>>([Some(4), None<Int64>])
        @Expect(YJson.toJson(values, codec: map), "{\"batch\":[5,null]}")
        values["batch"] = ArrayList<Option<Int64>>([Some(9)])
        @Expect(YJson.toJson(values, codec: map), "{\"batch\":[10]}")
        @Expect(YJson.fromJson("{\"batch\":[10]}", codec: map)["batch"][0].getOrThrow(), 9)
    }

    @TestCase
    func composedMapFallsBackForAnElementWithoutCompactCapability(): Unit {
        let codec = JsonCodecs.stringMap(StructuralInt64Codec())
        let stable = (codec as GeneratedStableCompactWriteCodecV1).getOrThrow()
        let values = HashMap<String, Int64>()
        values["batch"] = -7
        @Assert(!stable.supportsStableCompactWrite())
        let output = YJson.toJson(values, codec: codec)
        @Expect(output, "{\"batch\":-7}")
        @Expect(YJson.fromJson(output, codec: codec)["batch"], -7)
    }

    @TestCase
    func directListDispatchSupportsHandwrittenBulkCodec(): Unit {
        let codec = JsonCodecs.arrayList(CompactOrdinalCodec())
        let writer = JsonDirectWriter()
        writeJsonDirectWith(codec, ArrayList<Int64>([8, 2]), writer)
        let output = writer.finishString()
        @Assert(output, "[9,3]")
        let decoded = YJson.fromJson(output, codec: codec)
        @Expect(decoded[0], 8)
        @Expect(decoded[1], 2)
    }

    @TestCase
    func directDispatchEncodesSpecializedAndComposedCollections(): Unit {
        let ordinal = CompactOrdinalCodec()
        let option = JsonCodecs.option(ordinal)
        @Expect(encodeDirect(Some(5), option), "6")
        @Expect(encodeDirect([4, 6], JsonCodecs.array(ordinal)), "[5,7]")
        @Expect(encodeDirect(ArrayList<Option<Int64>>([None<Int64>, Some(5)]),
            JsonCodecs.arrayList(option)), "[null,6]")
        @Expect(encodeDirect([3, -7], JsonCodecs.array(JsonCodecs.int64)), "[3,-7]")
        @Expect(encodeDirect(ArrayList<Int64>([3, -7]), JsonCodecs.arrayList(JsonCodecs.int64)), "[3,-7]")
        @Expect(encodeDirect(ArrayList<String>(["a\n", "b"]), JsonCodecs.arrayList(JsonCodecs.string)),
            "[\"a\\n\",\"b\"]")

        let ordinates = HashMap<String, Int64>()
        ordinates["value"] = 4
        @Expect(encodeDirect(ordinates, JsonCodecs.stringMap(ordinal)), "{\"value\":5}")
        @Expect(encodeDirect(ordinates, JsonCodecs.stringMap(JsonCodecs.int64)), "{\"value\":4}")
        let rows = HashMap<String, Array<Int64>>()
        rows["row"] = [3, -7]
        @Expect(encodeDirect(rows, JsonCodecs.stringMap(JsonCodecs.array(JsonCodecs.int64))),
            "{\"row\":[3,-7]}")
    }

    @TestCase
    func nestedHandwrittenCodecRejectsMalformedCollectionValues(): Unit {
        let ordinal = CompactOrdinalCodec()
        let option = JsonCodecs.option(ordinal)
        let array = JsonCodecs.array(ordinal)
        let list = JsonCodecs.arrayList(ordinal)
        let map = JsonCodecs.stringMap(ordinal)
        let optionError = @AssertThrows[JsonException](YJson.fromJson("false", codec: option))
        let arrayError = @AssertThrows[JsonException](YJson.fromJson("[4,false]", codec: array))
        let listError = @AssertThrows[JsonException](YJson.fromJson("[4,false]", codec: list))
        let mapError = @AssertThrows[JsonException](YJson.fromJson("{\"code\":false}", codec: map))
        for (error in [optionError, arrayError, listError, mapError]) {
            @Expect(error.code, "parse_error")
        }
        let options = JsonReadOptions(maxDepth: 257)
        let duplicate = "{\"a/~\":4,\"a\\u002f~\":7}"
        let semanticError = @AssertThrows[JsonException](YJson.fromJson(duplicate, codec: map, options: options))
        @Expect(semanticError.code, "duplicate_key")
        let lastWins = JsonReadOptions(duplicateKeyPolicy: JsonDuplicateKeyPolicy.LastWins)
        @Expect(YJson.fromJson(duplicate, codec: map, options: lastWins)["a/~"], 6)
    }

    @TestCase
    func largeCursorSequenceRetainsEveryOrdinalInOrder(): Unit {
        let start: Int64 = 1000000000000000
        let text = StringBuilder()
        text.append("[")
        for (i in 0..256) {
            if (i > 0) { text.append(",") }
            text.append((start + i + 1).toString())
        }
        text.append("]")
        let item = JsonCodecs.option(CompactOrdinalCodec())
        let input = text.toString()
        let array = YJson.fromJson(input, codec: JsonCodecs.array(item))
        let list = YJson.fromJson(input, codec: JsonCodecs.arrayList(item))
        @Assert(array.size, 256)
        @Assert(list.size, 256)
        for (i in 0..256) {
            @Assert(array[i].getOrThrow(), start + i)
            @Assert(list[i].getOrThrow(), start + i)
        }
    }

    @TestCase
    func rawCapableBooleanMapUsesTapeWithoutLosingValues(): Unit {
        let codec = JsonCodecs.stringMap(JsonCodecs.bool)
        let flags = HashMap<String, Bool>()
        flags["enabled"] = true
        flags["disabled"] = false
        let tape = BackendTapeWriterV1()
        codec.write(flags, tape)
        let reader = BackendTapeReaderV1(tape.finishTape())
        let decoded = codec.read(reader)
        reader.expectEnd()
        @Assert(decoded.size, 2)
        @Expect(decoded["enabled"], true)
        @Expect(decoded["disabled"], false)
    }

    @TestCase
    func directNestedMapRejectsDuplicateObjectAfterDecodingValue(): Unit {
        let codec = JsonCodecs.stringMap(JsonCodecs.stringMap(JsonCodecs.bool))
        let valid = YJson.fromJson("{\"x\":{}}", codec: codec)
        @Assert(valid.size, 1)
        @Expect(valid["x"].isEmpty())
        let duplicate = "{\"x\":{\"enabled\":true},\"\\u0078\":{\"enabled\":false}}"
        let error = @AssertThrows[JsonException](YJson.fromJson(duplicate, codec: codec))
        @Expect(error.code, "duplicate_key")
        @Expect(error.path, "/x")
        let malformed = "{\"x\":{\"enabled\":true},\"\\u0078\":{\"enabled\":0}}"
        let badValue = @AssertThrows[JsonException](YJson.fromJson(malformed, codec: codec))
        @Expect(badValue.code, "parse_error")
    }

    @TestCase
    func collectionWritersPropagateOrdinalContractErrors(): Unit {
        let ordinal = CompactOrdinalCodec()
        let option = JsonCodecs.option(ordinal)
        let array = JsonCodecs.array(ordinal)
        let list = JsonCodecs.arrayList(ordinal)
        let map = JsonCodecs.stringMap(ordinal)
        let pretty = JsonWriteOptions.pretty()
        let badMap = HashMap<String, Int64>()
        badMap["code"] = Int64.Max
        let optionError = @AssertThrows[JsonException](option.write(Some(-1), BackendTapeWriterV1()))
        let arrayError = @AssertThrows[JsonException](YJson.toJson([4, -1], codec: array, options: pretty))
        let listError = @AssertThrows[JsonException](
            YJson.toJson(ArrayList<Int64>([4, -1]), codec: list, options: pretty))
        let mapError = @AssertThrows[JsonException](YJson.toJson(badMap, codec: map, options: pretty))
        let compactError = @AssertThrows[JsonException](YJson.toJson(badMap, codec: map))
        for (error in [optionError, arrayError, listError, mapError, compactError]) {
            @Expect(error.code, "ordinal_range")
        }
    }

    @TestCase
    func semanticTapeAndSpecializedIntMapKeepCollectionPolicy(): Unit {
        let ordinal = CompactOrdinalCodec()
        let option = JsonCodecs.option(ordinal)
        let array = JsonCodecs.array(ordinal)
        let list = JsonCodecs.arrayList(ordinal)
        let map = JsonCodecs.stringMap(ordinal)
        let optionTape = BackendTapeWriterV1()
        option.write(Some(6), optionTape)
        let optionReader = BackendTapeReaderV1(optionTape.finishTape())
        @Expect(optionReader.readInt64(), 7)
        let arrayTape = BackendTapeWriterV1()
        array.write(Array<Int64>(), arrayTape)
        @Expect(array.read(BackendTapeReaderV1(arrayTape.finishTape())).isEmpty())
        let listTape = BackendTapeWriterV1()
        list.write(ArrayList<Int64>(), listTape)
        @Expect(list.read(BackendTapeReaderV1(listTape.finishTape())).isEmpty())
        let mapTape = BackendTapeWriterV1()
        map.write(HashMap<String, Int64>(), mapTape)
        @Expect(map.read(BackendTapeReaderV1(mapTape.finishTape())).isEmpty())

        let ints = JsonCodecs.array(JsonCodecs.int64)
        let intTape = BackendTapeWriterV1()
        ints.write([13, -6], intTape)
        let intReader = BackendTapeReaderV1(intTape.finishTape())
        intReader.startArray()
        @Expect(intReader.readInt64(), 13)
        @Expect(intReader.readInt64(), -6)
        intReader.endArray()
        let intMap = JsonCodecs.stringMap(JsonCodecs.int64)
        let duplicate = "{\"a/~\":4,\"a\\u002f~\":7}"
        let err = @AssertThrows[JsonException](YJson.fromJson(duplicate, codec: intMap))
        @Expect(err.code, "duplicate_key")
        @Expect(err.path, "/a~1~0")
        let last = JsonReadOptions(duplicateKeyPolicy: JsonDuplicateKeyPolicy.LastWins)
        @Expect(YJson.fromJson(duplicate, codec: intMap, options: last)["a/~"], 7)
    }

    @TestCase
    func compactMapWriterPreservesLongPrefixAndSubsequentFieldSeparator(): Unit {
        let builder = StringBuilder()
        for (_ in 0..4097) { builder.append(" ") }
        let prefix = builder.toString()
        let values = HashMap<String, Int64>()
        values["value"] = 7
        let target = DirectBufferWriterTarget(capacity: 1)
        target.writeCompactInt64Map(prefix, values)
        @Expect(String.fromUtf8(target.buildBytes()), prefix + "{\"value\":7}")

        let keyBuilder = StringBuilder()
        for (_ in 0..81) { keyBuilder.append("k") }
        let key = keyBuilder.toString()
        let longKeyValues = HashMap<String, Int64>()
        longKeyValues[key] = 31
        let growth = DirectBufferWriterTarget(capacity: 16)
        growth.writeCompactInt64Map("", longKeyValues)
        @Expect(String.fromUtf8(growth.buildBytes()), "{\"${key}\":31}")

        let fields = DirectBufferWriterTarget(capacity: 1)
        fields.writeByte(b'{')
        let first = fields.writeObjectEntryNameInt64MapNoEscape(true, "x", values)
        let _ = fields.writeObjectEntryNameInt64MapNoEscape(first, "y", values)
        fields.writeByte(b'}')
        @Expect(String.fromUtf8(fields.buildBytes()), "{\"x\":{\"value\":7},\"y\":{\"value\":7}}")
    }
}
