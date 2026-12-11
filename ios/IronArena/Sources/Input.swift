import Foundation

/// Stato dei comandi touch, letto dal ciclo di gioco a ogni fotogramma.
final class InputState {
    /// Direzione del joystick: x = avanti/indietro (-1...1), y = su/giu' (-1...1).
    var stick: SIMD2<Float> = .zero
    var guardHeld = false

    private var pending: [FighterAction] = []

    func press(_ action: FighterAction) {
        pending.append(action)
        if pending.count > 4 { pending.removeFirst() }
    }

    /// Restituisce e svuota i tasti premuti dall'ultimo fotogramma.
    func consume() -> [FighterAction] {
        defer { pending.removeAll() }
        return pending
    }
}

enum FighterAction {
    case punch, kick
}
