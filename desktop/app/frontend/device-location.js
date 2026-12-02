/* Device coordinates stay in this window; they are never sent to the server. */
window.DEUSDeviceLocation = {
    start(navigatorObject, onLocation, onError) {
        if (!navigatorObject.geolocation) {
            onError('Геолокация недоступна в этом устройстве или окне.');
            return () => {};
        }
        const id = navigatorObject.geolocation.watchPosition(position => {
            const {latitude, longitude, accuracy} = position.coords;
            if (!Number.isFinite(latitude) || !Number.isFinite(longitude) ||
                Math.abs(latitude) > 90 || Math.abs(longitude) > 180 ||
                !Number.isFinite(accuracy) || accuracy < 0) {
                onError('Устройство вернуло некорректные координаты.');
                return;
            }
            onLocation({latitude, longitude, accuracy, timestamp: position.timestamp});
        }, error => {
            const messages = {
                1: 'Доступ к местоположению запрещён. Разрешите его в настройках устройства и повторите.',
                2: 'Устройство не смогло определить местоположение. Проверьте доступность геолокации.',
                3: 'Не удалось получить координаты за 20 секунд. Повторите попытку.'
            };
            onError(messages[error.code] || 'Не удалось определить местоположение.');
        }, {enableHighAccuracy: true, timeout: 20000, maximumAge: 30000});
        return () => navigatorObject.geolocation.clearWatch(id);
    }
};
