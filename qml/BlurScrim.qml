import QtQuick
import QtQuick.Effects

// Bulanık ve karartılmış arka örtü: Hızlı Bakış ve cam iletişim pencerelerinin (GlassDialog) arkası.
// backdrop yoksa ya da BlurScrim'in atasıysa yalnızca karartma dikdörtgeni çizilir.
Item {
    id: scrim
    objectName: "blurScrim"
    property Item backdrop: null
    property real dim: 0.55

    anchors.fill: parent

    readonly property bool _canBlur: {
        // saydamlık "Kapalı" ise (Theme.blur 0) yakalama da yapılmaz: yalnızca karartma kalır
        if (backdrop === null || !visible || width <= 0 || height <= 0 || Theme.blur <= 0)
            return false
        if (Window.window && !Window.window.visible)
            return false
        for (var p = scrim.parent; p; p = p.parent)
            if (p === backdrop)
                return false
        return true
    }

    ShaderEffectSource {
        id: grab
        objectName: "scrimGrab"
        anchors.fill: parent
        sourceItem: scrim._canBlur ? scrim.backdrop : null
        // arkası kipli pencerenin altında kalır; pencere etkin değilken her karede yakalamaya gerek yok
        live: scrim._canBlur && (scrim.Window.window ? scrim.Window.window.active : true)
        recursive: false
        visible: false
    }

    MultiEffect {
        objectName: "scrimBlur"
        anchors.fill: parent
        visible: scrim._canBlur
        source: scrim._canBlur ? grab : null
        blurEnabled: true
        blurMax: 64
        blur: 1
        brightness: -0.25
        autoPaddingEnabled: false
    }

    Rectangle {
        objectName: "scrimDim"
        anchors.fill: parent
        color: Theme.canvas
        opacity: scrim.dim
    }
}
