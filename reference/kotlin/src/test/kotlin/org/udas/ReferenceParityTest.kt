package org.udas

import com.fasterxml.jackson.core.JsonFactory
import com.fasterxml.jackson.core.StreamReadFeature
import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import java.nio.file.Files
import java.nio.file.Path
import java.util.concurrent.CompletableFuture

class ReferenceParityTest {
    private val mapper = ObjectMapper(JsonFactory.builder()
        .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION).build())

    private fun repositoryRoot(): Path {
        var current = Path.of("").toAbsolutePath().normalize()
        while (current.parent != null) {
            if (Files.exists(current.resolve("tests/vectors/basic-message.json"))) return current
            current = current.parent
        }
        throw IllegalStateException("could not locate UDAS repository root")
    }

    private fun readJson(path: String): JsonNode = mapper.readTree(repositoryRoot().resolve(path).toFile())

    private fun hex(raw: ByteArray): String = raw.joinToString("") { "%02x".format(it.toInt() and 0xFF) }

    @Test
    fun messageGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/basic-message.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val raw = vector.path("wire_hex").asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            if (vector.path("valid").asBoolean()) {
                assertDoesNotThrow({ ProtocolCodec.decodeMessage(raw) }, name)
            } else {
                assertThrows(ProtocolException::class.java) { ProtocolCodec.decodeMessage(raw) }
            }
        }
    }

    @Test
    fun protocolInfoGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/protocol-info.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val raw = vector.path("wire_hex").asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            if (vector.path("valid").asBoolean()) {
                val info = ProtocolCodec.parseProtocolInfo(raw)
                assertEquals(vector.path("base_compatible").asBoolean(), info.baseCompatible, name)
            } else {
                assertThrows(ProtocolException::class.java) { ProtocolCodec.parseProtocolInfo(raw) }
            }
        }
    }

    @Test
    fun schemaValueEncodingGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/value-encoding.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val schema = vector.path("schema")
            val value = vector.path("value")
            val allowJson = vector.path("allow_utf8_json").asBoolean(false)
            val encoded = ValueCodec.encodeValue(schema, value, allowJson)
            assertEquals(vector.path("wire_hex").asText(), hex(encoded), name)
            val decoded = ValueCodec.decodeValue(schema, encoded, allowJson)
            val reencoded = ValueCodec.encodeValue(schema, decoded, allowJson)
            assertArrayEquals(encoded, reencoded, name)
        }
    }

    @Test
    fun deviceModelSchemaAndReferenceModelValidate() {
        val schema = readJson("schemas/device-model.schema.json")
        val model = readJson("examples/device-model-sensor.json")
        val loaded = DeviceModel.fromJson(mapper.writeValueAsString(model), schema)
        assertTrue(loaded.capabilities.isNotEmpty())
        assertTrue(loaded.resources.isNotEmpty())
        assertEquals("property", loaded.getResource("org.udas.property.temperature").path("kind").asText())
    }

    @Test
    fun bootstrapResponseLoadsModelThroughGenericResponse() {
        val model = readJson("examples/device-model-sensor.json")
        val modelSchema = readJson("schemas/device-model.schema.json")
        val valueSchema = mapper.readTree("""{"type":"object","x-udas-wire-type":"UTF8_JSON"}""")
        val result = ValueCodec.encodeValue(valueSchema, model, allowUtf8Json = true)
        val frame = ProtocolCodec.encodeMessage(MessageType.RESPONSE, 41, listOf(
            TlvField(3, "org.udas.core.device_model".toByteArray(Charsets.UTF_8)),
            TlvField(6, byteArrayOf(ResultStatus.COMPLETED.wire.toByte())),
            TlvField(5, result)
        ))
        val loaded = DeviceModel.fromBootstrapResponse(frame, modelSchema, 41)
        assertEquals(model.path("identity").path("model_id").asText(), loaded.identity.path("model_id").asText())
    }

    @Test
    fun valueCodecRejectsReservedNestedMemberId() {
        val schema = mapper.readTree("""{
          "type":"object","x-udas-wire-type":"NESTED_TLV","properties":{
            "bad":{"type":"boolean","x-udas-wire-type":"U8","x-udas-false":0,"x-udas-true":1,"x-udas-member-id":32767}
          }
        }""")
        assertThrows(ProtocolException::class.java) { ValueCodec.validateWireSchema(schema) }
    }
    @Test
    fun genericPropertyClientBuildsAndDecodesByModel() {
        val schema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-sensor.json")), schema)
        val client = ResourceClient(model)
        val resourceId = "org.udas.property.temperature"
        val request = ProtocolCodec.decodeMessage(client.buildPropertyRead(resourceId, 51))
        assertEquals(MessageType.REQUEST, request.messageType)
        assertEquals(ResourceKind.PROPERTY.wire, request.fields[FieldIds.RESOURCE_KIND]!!.value[0].toInt() and 0xFF)

        val resource = model.getResource(resourceId)
        val result = ValueCodec.encodeValue(resource["value_schema"], mapper.readTree("22.5"))
        val responseFrame = ProtocolCodec.encodeMessage(MessageType.RESPONSE, 51, listOf(
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte())),
            TlvField(FieldIds.RESULT, result)
        ))
        val response = client.decodeResponse(responseFrame, resourceId, 51, "read")
        assertEquals(22.5, response.result!!.doubleValue())
    }

    @Test
    fun genericOperationClientSupportsAsyncAcceptance() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val packageDoc = readJson("examples/vendor-extension-climate.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(packageDoc["device_model"]), modelSchema)
        val client = ResourceClient(model)
        val resourceId = "com.acme.climate_control.clean_filter"
        val request = client.buildOperationInvoke(resourceId, mapper.readTree("""{"confirm":true}"""), 52, ByteArray(16) { it.toByte() })
        assertEquals(MessageType.REQUEST, ProtocolCodec.decodeMessage(request).messageType)
        val responseFrame = ProtocolCodec.encodeMessage(MessageType.RESPONSE, 52, listOf(
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.ACCEPTED.wire.toByte())),
            TlvField(FieldIds.OPERATION_INSTANCE_ID, ByteArray(16) { 7 })
        ))
        val response = client.decodeResponse(responseFrame, resourceId, 52, "invoke")
        assertEquals(ResultStatus.ACCEPTED, response.status)
        assertArrayEquals(ByteArray(16) { 7 }, response.operationInstanceId)
    }

    @Test
    fun genericEventClientDecodesSchemaPayloadAndSequence() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-sensor.json")), modelSchema)
        val client = ResourceClient(model)
        val resourceId = "org.udas.event.threshold_alarm"
        val payload = mapper.readTree("""{"sensor":"temperature","value":24.5,"threshold":23.0}""")
        val resource = model.getResource(resourceId)
        val encodedPayload = ValueCodec.encodeValue(resource["payload_schema"], payload)
        val frame = ProtocolCodec.encodeMessage(MessageType.EVENT, 0, listOf(
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.EVENT_PAYLOAD, encodedPayload),
            TlvField(FieldIds.EVENT_EPOCH, byteArrayOf(1, 0, 0, 0)),
            TlvField(FieldIds.EVENT_SEQUENCE, byteArrayOf(3, 0, 0, 0))
        ))
        val event = client.decodeEvent(frame)
        assertEquals(resourceId, event.resourceId)
        assertEquals("temperature", event.payload.path("sensor").asText())
        assertEquals(24.5, event.payload.path("value").doubleValue())
        assertEquals(23.0, event.payload.path("threshold").doubleValue())
        assertEquals(3L, event.sequence)
        assertEquals(1L, event.epoch)
    }

    @Test
    fun genericResourceServerHandlesPropertyAndAsyncOperation() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val packageDoc = readJson("examples/vendor-extension-climate.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(packageDoc["device_model"]), modelSchema)
        val targetId = "com.acme.climate_control.target_temperature"
        val cleanId = "com.acme.climate_control.clean_filter"
        val context = SecurityContext(linkEncrypted = true, principalId = "owner-1", roles = setOf("owner"))
        val server = ResourceServer(
            model,
            properties = mapOf(targetId to PropertyBinding(
                read = { mapper.readTree("21.0") },
                write = { value, _ -> PropertyWriteResult(value) }
            )),
            operations = mapOf(cleanId to { _, _ -> OperationAccepted(ByteArray(16) { 9 }) }),
            securityContextProvider = { context },
            bootstrapAuthorizer = { it.linkEncrypted }
        )
        val client = ResourceClient(model)
        val writeFrame = client.buildPropertyWrite(targetId, mapper.readTree("23.5"), 61)
        val writeResponse = client.decodeResponse(server.handleRequest(writeFrame), targetId, 61, "write")
        assertEquals(ResultStatus.COMPLETED, writeResponse.status)
        assertEquals(23.5, writeResponse.result!!.doubleValue())

        val invokeFrame = client.buildOperationInvoke(cleanId, mapper.readTree("""{"confirm":true}"""), 62, ByteArray(16) { it.toByte() })
        val invokeResponse = client.decodeResponse(server.handleRequest(invokeFrame), cleanId, 62, "invoke")
        assertEquals(ResultStatus.ACCEPTED, invokeResponse.status)
        assertArrayEquals(ByteArray(16) { 9 }, invokeResponse.operationInstanceId)
    }

    @Test
    fun genericResourceServerFailsClosedBeforePropertyHandler() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-sensor.json")), modelSchema)
        val resourceId = "org.udas.property.temperature"
        var invoked = false
        val server = ResourceServer(
            model,
            properties = mapOf(resourceId to PropertyBinding(read = { invoked = true; mapper.readTree("20.0") }))
        )
        val request = ResourceClient(model).buildPropertyRead(resourceId, 63)
        val response = ProtocolCodec.decodeMessage(server.handleRequest(request))
        assertEquals(ResultStatus.FAILED.wire, response.fields[FieldIds.RESULT_STATUS]!!.value[0].toInt() and 0xFF)
        assertEquals(0x0401, (response.fields[FieldIds.ERROR_CODE]!!.value[0].toInt() and 0xFF) or
            ((response.fields[FieldIds.ERROR_CODE]!!.value[1].toInt() and 0xFF) shl 8))
        assertFalse(invoked)
    }

    @Test
    fun genericResourceServerAuthorizesBootstrapAndEventDelivery() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-sensor.json")), modelSchema)
        val context = SecurityContext(linkEncrypted = true)
        val server = ResourceServer(
            model,
            securityContextProvider = { context },
            bootstrapAuthorizer = { it.linkEncrypted }
        )
        val bootstrap = ResourceClient.buildModelRead(64)
        val bootstrapResponse = server.handleRequest(bootstrap)
        val loaded = DeviceModel.fromBootstrapResponse(bootstrapResponse, modelSchema, 64)
        assertEquals(model.modelVersion, loaded.modelVersion)

        val eventFrame = server.emitEvent(
            "org.udas.event.threshold_alarm",
            mapper.readTree("""{"sensor":"temperature","value":24.5,"threshold":23.0}"""),
            epoch = 1,
            sequence = 2
        )
        val event = ResourceClient(model).decodeEvent(eventFrame)
        assertEquals(2L, event.sequence)
    }

    @Test
    fun bleFragmentationGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/fragmentation.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val reassembler = BleFragmentReassembler(4096)
            var completed: ByteArray? = null
            var rejected = false
            for (fragmentNode in vector.path("fragments")) {
                val fragment = fragmentNode.asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
                try {
                    reassembler.feed(fragment, 100L)?.let { completed = it }
                } catch (_: ProtocolException) {
                    rejected = true
                    break
                }
            }
            if (vector.path("valid").asBoolean()) {
                assertFalse(rejected, name)
                assertNotNull(completed, name)
                assertEquals(vector.path("logical_hex").asText(), hex(completed!!), name)
                assertDoesNotThrow({ ProtocolCodec.decodeMessage(completed!!) }, name)
            } else {
                assertTrue(rejected || completed == null, name)
            }
        }
    }

    @Test
    fun bleFragmentReassemblyExpiresAndResetRestartsTransferSequence() {
        val fragment = readJson("tests/vectors/fragmentation.json").path("vectors")[0].path("fragments")[0]
            .asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val reassembler = BleFragmentReassembler(4096, timeoutMs = 100)
        assertNull(reassembler.feed(fragment, 10))
        assertTrue(reassembler.hasActiveTransfer())
        assertTrue(reassembler.expire(110))
        assertFalse(reassembler.hasActiveTransfer())
        reassembler.reset()
        assertNull(reassembler.feed(fragment, 120))
        assertTrue(reassembler.hasActiveTransfer())
    }

    @Test
    fun bleFragmenterMatchesSharedMtu23Vector() {
        val vector = readJson("tests/vectors/fragmentation.json").path("vectors")[0]
        val logical = vector.path("logical_hex").asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val expected = vector.path("fragments").map { it.asText() }
        val fragmenter = BleFragmenter(attMtu = 23, maxLogicalMessage = 4096)
        val actual = fragmenter.fragment(logical).map { hex(it) }
        assertEquals(expected, actual)
        assertTrue(actual.all { it.length / 2 <= 20 })
    }

    @Test
    fun gattSessionNegotiatesProtocolFragmentsWritesAndReassemblesNotifications() {
        class FakeGattIo : UdasGattIo {
            val writes = mutableListOf<Pair<ByteArray, Boolean>>()
            var notificationListener: ((ByteArray) -> Unit)? = null
            var disconnected = false
            val cccdAcknowledgement = CompletableFuture<Void>()
            override fun connectAndDiscover(): CompletableFuture<Void> = CompletableFuture<Void>().also { it.complete(null) }
            override fun negotiatedMtu(): Int = 23
            override fun readProtocolInfo(): CompletableFuture<ByteArray> =
                CompletableFuture.completedFuture("0108010001000010".chunked(2).map { it.toInt(16).toByte() }.toByteArray())
            override fun writeControlPoint(value: ByteArray, withResponse: Boolean): CompletableFuture<Void> {
                writes += value.copyOf() to withResponse
                return CompletableFuture<Void>().also { it.complete(null) }
            }
            override fun setDataNotificationListener(listener: ((ByteArray) -> Unit)?) {
                notificationListener = listener
            }
            override fun enableDataNotifications(): CompletableFuture<Void> = cccdAcknowledgement
            override fun disconnect(): CompletableFuture<Void> {
                disconnected = true
                return CompletableFuture<Void>().also { it.complete(null) }
            }
            fun notify(value: ByteArray) { notificationListener?.invoke(value) }
        }

        val transport = FakeGattIo()
        val session = UdasGattSession(transport)
        var received: UdasMessage? = null
        session.setMessageListener { message, _ -> received = message }
        val initialization = session.initialize()
        assertEquals(UdasSessionState.INITIALIZING, session.state)
        assertFalse(initialization.isDone)
        transport.cccdAcknowledgement.complete(null)
        val info = initialization.join()
        assertEquals(1, info.protocolMajor)
        assertEquals(UdasSessionState.READY, session.state)

        val request = ProtocolCodec.encodeMessage(MessageType.REQUEST, 71, listOf(
            TlvField(FieldIds.RESOURCE_KIND, byteArrayOf(ResourceKind.PROPERTY.wire.toByte())),
            TlvField(FieldIds.RESOURCE_ID, "org.udas.property.temperature".toByteArray(Charsets.UTF_8))
        ))
        session.send(request, withResponse = false).join()
        assertTrue(transport.writes.isNotEmpty())
        assertTrue(transport.writes.all { it.first.size <= 20 && !it.second })
        val outboundReassembler = BleFragmentReassembler(4096)
        var assembled: ByteArray? = null
        transport.writes.forEach { outboundReassembler.feed(it.first, 10)?.let { frame -> assembled = frame } }
        assertArrayEquals(request, assembled)

        val response = ProtocolCodec.encodeMessage(MessageType.RESPONSE, 71, listOf(
            TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte()))
        ))
        BleFragmenter(23).fragment(response).forEach(transport::notify)
        assertEquals(MessageType.RESPONSE, received!!.messageType)
        assertEquals(71L, received!!.transactionId)

        session.close().join()
        assertEquals(UdasSessionState.DISCONNECTED, session.state)
        assertTrue(transport.disconnected)
    }

    @Test
    fun gattSessionCloseDuringInitializationCannotReturnToReady() {
        class DelayedGattIo : UdasGattIo {
            val connect = CompletableFuture<Void>()
            override fun connectAndDiscover(): CompletableFuture<Void> = connect
            override fun negotiatedMtu(): Int = 23
            override fun readProtocolInfo(): CompletableFuture<ByteArray> =
                CompletableFuture.completedFuture("0108010001000010".chunked(2).map { it.toInt(16).toByte() }.toByteArray())
            override fun writeControlPoint(value: ByteArray, withResponse: Boolean): CompletableFuture<Void> =
                CompletableFuture<Void>().also { it.complete(null) }
            override fun setDataNotificationListener(listener: ((ByteArray) -> Unit)?) = Unit
            override fun disconnect(): CompletableFuture<Void> =
                CompletableFuture<Void>().also { it.complete(null) }
        }
        val transport = DelayedGattIo()
        val session = UdasGattSession(transport)
        val initialization = session.initialize()
        assertEquals(UdasSessionState.INITIALIZING, session.state)
        session.close().join()
        assertEquals(UdasSessionState.DISCONNECTED, session.state)
        transport.connect.complete(null)
        assertThrows(java.util.concurrent.CompletionException::class.java) { initialization.join() }
        assertEquals(UdasSessionState.DISCONNECTED, session.state)
    }

    @Test
    fun kotlinVersionedPropertyUsesAtomicHandlerSnapshotAndExpectedVersion() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val packageDoc = readJson("examples/vendor-extension-climate.json")
        val document = mapper.readTree(mapper.writeValueAsString(packageDoc["device_model"]))
        val resourceId = "com.acme.climate_control.target_temperature"
        val resourceNode = document.path("resources").first { it.path("resource_id").asText() == resourceId }
        (resourceNode as com.fasterxml.jackson.databind.node.ObjectNode).put("state_versioned", true)
        val model = DeviceModel.fromJson(mapper.writeValueAsString(document), modelSchema)
        var value = mapper.readTree("22.0")
        var version = 10L
        val server = ResourceServer(
            model,
            properties = mapOf(resourceId to PropertyBinding(
                read = { PropertyReadResult(value, version) },
                write = { next, expected ->
                    if (expected != null && expected != version) throw RemoteFailure(0x03, 0x0305, "STATE_CONFLICT")
                    value = next
                    version++
                    PropertyWriteResult(value, version)
                }
            )),
            securityContextProvider = { SecurityContext(linkEncrypted = true, principalId = "test-principal") }
        )
        val client = ResourceClient(model)
        val readFrame = client.buildPropertyRead(resourceId, 81)
        val readResponse = client.decodeResponse(server.handleRequest(readFrame), resourceId, 81, "read")
        assertEquals(10L, readResponse.stateVersion)

        val writeFrame = client.buildPropertyWrite(resourceId, mapper.readTree("23.0"), 82, expectedStateVersion = 10)
        val writeResponse = client.decodeResponse(server.handleRequest(writeFrame), resourceId, 82, "write")
        assertEquals(11L, writeResponse.stateVersion)
        assertEquals(23.0, writeResponse.result!!.doubleValue())

        val staleFrame = client.buildPropertyWrite(resourceId, mapper.readTree("24.0"), 83, expectedStateVersion = 10)
        val staleResponse = client.decodeResponse(server.handleRequest(staleFrame), resourceId, 83, "write")
        assertEquals(ResultStatus.FAILED, staleResponse.status)
        assertEquals(0x0305, staleResponse.error!!.code)
    }

    @Test
    fun thirdCategoryLightingModelUsesUnchangedGenericKotlinClientAndServer() {
        val modelSchema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-lighting.json")), modelSchema)
        val brightnessId = "com.example.lighting.brightness"
        val sceneId = "com.example.lighting.activate_scene"
        val eventId = "com.example.lighting.state_changed"
        val server = ResourceServer(
            model,
            properties = mapOf(brightnessId to PropertyBinding(
                read = { mapper.readTree("65") },
                write = { value, _ -> value }
            )),
            operations = mapOf(sceneId to { _, _ -> mapper.readTree("""{"activated":true}""") }),
            securityContextProvider = { SecurityContext(linkEncrypted = true, principalId = "lighting-user") }
        )
        val client = ResourceClient(model)
        val write = client.buildPropertyWrite(brightnessId, mapper.readTree("80"), 91)
        val writeResponse = client.decodeResponse(server.handleRequest(write), brightnessId, 91, "write")
        assertEquals(80, writeResponse.result!!.intValue())

        val invoke = client.buildOperationInvoke(sceneId, mapper.readTree("""{"scene_id":"relax"}"""), 92)
        val invokeResponse = client.decodeResponse(server.handleRequest(invoke), sceneId, 92, "invoke")
        assertEquals(true, invokeResponse.result!!.path("activated").booleanValue())

        val eventFrame = server.emitEvent(eventId, mapper.readTree("""{"brightness":80,"color_temperature":3000}"""))
        val event = client.decodeEvent(eventFrame)
        assertEquals(80, event.payload.path("brightness").intValue())
        assertEquals(3000, event.payload.path("color_temperature").intValue())
    }

    @Test
    fun bleReassemblerRejectsFragmentsArrivingAfterTransferTimeout() {
        val fragments = readJson("tests/vectors/fragmentation.json").path("vectors")[0].path("fragments")
            .map { it.asText().chunked(2).map { byte -> byte.toInt(16).toByte() }.toByteArray() }
        val reassembler = BleFragmentReassembler(4096, timeoutMs = 100)
        assertNull(reassembler.feed(fragments[0], 10))
        assertThrows(ProtocolException::class.java) { reassembler.feed(fragments[1], 110) }
        assertFalse(reassembler.hasActiveTransfer())
    }

    @Test
    fun gattServerSessionReassemblesRequestsAndNotifiesResponsesAndEvents() {
        class FakeGattServerIo : UdasGattServerIo {
            val notifications = mutableListOf<ByteArray>()
            override fun negotiatedMtu(connectionId: String): Int = 23
            override fun notifyData(connectionId: String, value: ByteArray): CompletableFuture<Void> {
                notifications += value.copyOf()
                return CompletableFuture<Void>().also { it.complete(null) }
            }
        }

        val modelSchema = readJson("schemas/device-model.schema.json")
        val model = DeviceModel.fromJson(mapper.writeValueAsString(readJson("examples/device-model-sensor.json")), modelSchema)
        val resourceId = "org.udas.property.temperature"
        val resourceServer = ResourceServer(
            model,
            properties = mapOf(resourceId to PropertyBinding(read = { mapper.readTree("21.5") })),
            securityContextProvider = { SecurityContext(linkEncrypted = true) }
        )
        val protocolInfo = "0108010001000010".chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        val io = FakeGattServerIo()
        val session = UdasGattServerSession("connection-1", io, resourceServer, protocolInfo, 4096)
        assertArrayEquals(protocolInfo, session.readProtocolInfoValue())

        val client = ResourceClient(model)
        val request = client.buildPropertyRead(resourceId, 101)
        val requestFragments = BleFragmenter(23).fragment(request)
        requestFragments.forEach { session.onControlPointWrite(it).join() }
        val responseReassembler = BleFragmentReassembler(4096)
        var responseFrame: ByteArray? = null
        io.notifications.forEach { responseReassembler.feed(it, 100)?.let { complete -> responseFrame = complete } }
        val response = client.decodeResponse(responseFrame!!, resourceId, 101, "read")
        assertEquals(21.5, response.result!!.doubleValue())

        io.notifications.clear()
        session.emitEvent(
            "org.udas.event.threshold_alarm",
            mapper.readTree("""{"sensor":"temperature","value":24.5,"threshold":23.0}"""),
            epoch = 1,
            sequence = 4
        ).join()
        val eventReassembler = BleFragmentReassembler(4096)
        var logicalEvent: ByteArray? = null
        io.notifications.forEach { eventReassembler.feed(it, 200)?.let { complete -> logicalEvent = complete } }
        val event = client.decodeEvent(logicalEvent!!)
        assertEquals(4L, event.sequence)

        session.close()
        assertThrows(java.util.concurrent.CompletionException::class.java) {
            session.onControlPointWrite(requestFragments.first()).join()
        }
    }

}
