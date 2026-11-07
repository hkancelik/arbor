import QtQuick
import QtQuick.Controls.Basic

// Arama kutusundaki "Süzgeçler" menüsü: tür, boyut, tarih seçince sorguya ilgili süzgeç belirteci eklenir.
PMenu {
    id: m
    signal picked(string token)
    signal cleared()

    component Item2: PMenuItem {
        property string token
        onTriggered: m.picked(token)
    }

    PMenu {
        title: qsTr("Tür")
        Item2 { text: qsTr("Video"); token: qsTr("tür:video"); icon.name: "video-x-generic" }
        Item2 { text: qsTr("Resim"); token: qsTr("tür:resim"); icon.name: "image-x-generic" }
        Item2 { text: qsTr("Ses"); token: qsTr("tür:ses"); icon.name: "audio-x-generic" }
        Item2 { text: qsTr("Belge"); token: qsTr("tür:belge"); icon.name: "x-office-document" }
        Item2 { text: qsTr("Arşiv"); token: qsTr("tür:arşiv"); icon.name: "package-x-generic" }
        Item2 { text: qsTr("Klasör"); token: qsTr("tür:klasör"); icon.name: "folder" }
        Item2 { text: qsTr("Kod"); token: qsTr("tür:kod"); icon.name: "text-x-script" }
    }
    PMenu {
        title: qsTr("Boyut")
        Item2 { text: qsTr("1 GB'tan büyük"); token: qsTr("boyut:>1G") }
        Item2 { text: qsTr("100 MB'tan büyük"); token: qsTr("boyut:>100M") }
        Item2 { text: qsTr("1 MB'tan büyük"); token: qsTr("boyut:>1M") }
        Item2 { text: qsTr("1 MB'tan küçük"); token: qsTr("boyut:<1M") }
        Item2 { text: qsTr("1 KB'tan küçük"); token: qsTr("boyut:<1k") }
    }
    PMenu {
        title: qsTr("Tarih")
        Item2 { text: qsTr("Bugün"); token: qsTr("tarih:bugün") }
        Item2 { text: qsTr("Son 7 gün"); token: qsTr("tarih:<7d") }
        Item2 { text: qsTr("Son 30 gün"); token: qsTr("tarih:<30d") }
        Item2 { text: qsTr("Son 1 yıl"); token: qsTr("tarih:<1y") }
        Item2 { text: qsTr("1 yıldan eski"); token: qsTr("tarih:>1y") }
    }
    PMenuSeparator {}
    PMenuItem { text: qsTr("Süzgeçleri temizle"); icon.name: "edit-clear"; onTriggered: m.cleared() }
}
