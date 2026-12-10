idf_component_register(SRCS "main.c"
                       INCLUDE_DIRS "."
                       REQUIRES nvs_flash esp_wifi esp_netif esp_websocket_client json driver esp_driver_i2c esp_driver_i2s)


