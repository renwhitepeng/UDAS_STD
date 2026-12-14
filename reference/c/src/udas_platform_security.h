#ifndef UDAS_PLATFORM_SECURITY_H
#define UDAS_PLATFORM_SECURITY_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Firmware integration boundary. Every callback MUST read local trusted
 * BLE-stack / identity-subsystem state for the exact live connection.
 * Never populate these facts from UDAS packets, mobile UI or peer metadata.
 */
typedef struct {
    bool link_encrypted;
    bool link_authenticated;
    bool bonded;
    bool principal_authenticated;
    bool credential_valid;
    uint32_t connection_generation;
    const char *principal_id;
} udas_security_snapshot_t;

typedef struct {
    bool (*read_link_encrypted)(void *user, uint16_t connection_handle, bool *value);
    bool (*read_link_authenticated)(void *user, uint16_t connection_handle, bool *value);
    bool (*read_bonded)(void *user, uint16_t connection_handle, bool *value);
    bool (*read_principal)(void *user, uint16_t connection_handle,
                           const char **principal_id, bool *authenticated,
                           bool *credential_valid);
    bool (*read_generation)(void *user, uint16_t connection_handle, uint32_t *generation);
    void *user;
} udas_platform_security_source_t;

typedef struct {
    bool require_link_encryption;
    bool require_link_authentication;
    bool require_bonding;
    bool require_application_authorization;
} udas_resource_security_t;

typedef struct {
    bool (*is_generation_current)(void *user, uint16_t connection_handle,
                                  uint32_t captured_generation);
    bool (*authorize)(void *user, const char *principal_id,
                      uint16_t connection_handle, uint32_t generation,
                      uint8_t action);
    void *user;
} udas_application_authorizer_t;

typedef enum {
    UDAS_SECURITY_OK = 0,
    UDAS_SECURITY_ENCRYPTION_REQUIRED = 0x0401,
    UDAS_SECURITY_AUTHENTICATION_REQUIRED = 0x0402,
    UDAS_SECURITY_AUTHORIZATION_DENIED = 0x0403,
    UDAS_SECURITY_CREDENTIAL_EXPIRED = 0x0404,
    UDAS_SECURITY_BONDING_REQUIRED = 0x0406,
    UDAS_SECURITY_SOURCE_UNAVAILABLE = 0x04FF
} udas_security_result_t;

/* Collects an immutable request-time snapshot. Missing callback/evidence fails closed. */
udas_security_result_t udas_platform_security_snapshot(
    const udas_platform_security_source_t *source,
    uint16_t connection_handle,
    udas_security_snapshot_t *out);

/* Evaluates each declared dimension independently; caller dispatches only on OK. */
udas_security_result_t udas_platform_security_authorize(
    const udas_security_snapshot_t *snapshot,
    const udas_resource_security_t *policy,
    const udas_application_authorizer_t *authorizer,
    uint16_t connection_handle,
    uint8_t action);

#ifdef __cplusplus
}
#endif
#endif
