import SwiftUI
import RealityKit

struct GameScreen: View {
    @State private var game = Game()

    var body: some View {
        ZStack {
            ArenaView(game: game)
            HUDView(hud: game.hud, onRestart: { game.restart() })
            ControlsView(input: game.input)
        }
        .background(Color.black)
    }
}

/// Vista RealityKit senza fotocamera (niente AR): solo la scena 3D.
struct ArenaView: UIViewRepresentable {
    let game: Game

    func makeUIView(context: Context) -> ARView {
        let view = ARView(frame: .zero, cameraMode: .nonAR, automaticallyConfigureSession: false)
        view.environment.background = .color(UIColor(red: 0.04, green: 0.04, blue: 0.05, alpha: 1))
        view.renderOptions.insert(.disableMotionBlur)
        game.attach(to: view)
        return view
    }

    func updateUIView(_ uiView: ARView, context: Context) {}
}
