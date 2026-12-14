#include "udas_platform_security.h"

#include <string.h>

udas_security_result_t udas_platform_security_snapshot(
    const udas_platform_security_source_t *source,
    uint16_t connection_handle,
    udas_security_snapshot_t *out) {
    uint32_t generation = 0U;
    uint32_t generation_after = 0U;
    const char *principal_id = NULL;
    bool encrypted = false;
    bool authenticated = false;
    bool bonded = false;
    bool principal_authenticated = false;
    bool credential_valid = false;

    if (out == NULL) {
        return UDAS_SECURITY_SOURCE_UNAVAILABLE;
    }
    /* A failed collection must never leave caller-owned stale facts usable. */
    memset(out, 0, sizeof(*out));
    if (source == NULL ||
        source->read_link_encrypted == NULL ||
        source->read_link_authenticated == NULL ||
        source->read_bonded == NULL ||
        source->read_principal == NULL ||
        source->read_generation == NULL) {
        return UDAS_SECURITY_SOURCE_UNAVAILABLE;
    }
    if (!source->read_generation(source->user, connection_handle, &generation) ||
        !source->read_link_encrypted(source->user, connection_handle, &encrypted) ||
        !source->read_link_authenticated(source->user, connection_handle, &authenticated) ||
        !source->read_bonded(source->user, connection_handle, &bonded) ||
        !source->read_principal(source->user, connection_handle, &principal_id,
                                &principal_authenticated, &credential_valid)) {
        return UDAS_SECURITY_SOURCE_UNAVAILABLE;
    }
    if (!source->read_generation(source->user, connection_handle, &generation_after)) {
        return UDAS_SECURITY_SOURCE_UNAVAILABLE;
    }
    if (generation_after != generation) {
        return UDAS_SECURITY_AUTHORIZATION_DENIED;
    }

    out->link_encrypted = encrypted;
    out->link_authenticated = authenticated;
    out->bonded = bonded;
    out->principal_authenticated = principal_authenticated;
    out->credential_valid = credential_valid;
    out->connection_generation = generation;
    out->principal_id = principal_id;
    return UDAS_SECURITY_OK;
}

udas_security_result_t udas_platform_security_authorize(
    const udas_security_snapshot_t *snapshot,
    const udas_resource_security_t *policy,
    const udas_application_authorizer_t *authorizer,
    uint16_t connection_handle,
    uint8_t action) {
    if (snapshot == NULL || policy == NULL || authorizer == NULL ||
        authorizer->is_generation_current == NULL) {
        return UDAS_SECURITY_SOURCE_UNAVAILABLE;
    }
    if (!authorizer->is_generation_current(authorizer->user, connection_handle,
                                           snapshot->connection_generation)) {
        return UDAS_SECURITY_AUTHORIZATION_DENIED;
    }

    if (policy->require_link_encryption && !snapshot->link_encrypted) {
        return UDAS_SECURITY_ENCRYPTION_REQUIRED;
    }
    if (policy->require_link_authentication && !snapshot->link_authenticated) {
        return UDAS_SECURITY_AUTHENTICATION_REQUIRED;
    }
    if (policy->require_bonding && !snapshot->bonded) {
        return UDAS_SECURITY_BONDING_REQUIRED;
    }
    if (policy->require_application_authorization) {
        if (!snapshot->principal_authenticated || snapshot->principal_id == NULL ||
            snapshot->principal_id[0] == '\0') {
            return UDAS_SECURITY_AUTHORIZATION_DENIED;
        }
        if (!snapshot->credential_valid) {
            return UDAS_SECURITY_CREDENTIAL_EXPIRED;
        }
        if (authorizer == NULL || authorizer->authorize == NULL ||
            !authorizer->authorize(authorizer->user, snapshot->principal_id,
                                   connection_handle, snapshot->connection_generation, action)) {
            return UDAS_SECURITY_AUTHORIZATION_DENIED;
        }
    }
    return UDAS_SECURITY_OK;
}
