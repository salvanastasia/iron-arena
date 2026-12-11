import Foundation
import RealityKit
import UIKit

/// Intervalli di animazione esportati da Blender (blender/export_fighter.py).
struct ClipTable: Decodable {
    struct Clip: Decodable {
        let start: Double
        let end: Double
        let loop: Bool
    }
    let fps: Double
    let clips: [String: Clip]
}

/// Dati di una mossa: tempi in secondi dall'inizio dell'animazione.
struct MoveData {
    let clip: String
    let activeStart: Double
    let activeEnd: Double
    let duration: Double
    let damage: Float
    let reach: Float
    let stun: Double
}

enum FighterState: Equatable {
    case idle, walkForward, walkBack, guarding
    case attacking
    case hit(remaining: Double)
    case ko, win
}

final class Fighter {
    let name: String
    let root = Entity()          // posizione e orientamento nell'arena
    private var model: Entity?
    private var clipTable: ClipTable?
    private var resources: [String: AnimationResource] = [:]
    private var currentClip = ""
    private var playback: AnimationPlaybackController?

    // stato di gioco
    var x: Float = 0
    var health: Float = 100
    var state: FighterState = .idle
    var facing: Float = 1        // +1 guarda verso +X, -1 verso -X
    private(set) var move: MoveData?
    private(set) var moveTime: Double = 0
    private(set) var moveHasHit = false

    static let walkSpeed: Float = 1.4
    static let punch = MoveData(clip: "punch", activeStart: 0.13, activeEnd: 0.24, duration: 0.45,
                                damage: 7, reach: 1.05, stun: 0.30)
    static let kick = MoveData(clip: "kick", activeStart: 0.24, activeEnd: 0.38, duration: 0.70,
                               damage: 12, reach: 1.30, stun: 0.45)

    init(name: String, tint: UIColor) {
        self.name = name
        load(tint: tint)
    }

    // MARK: caricamento

    private func load(tint: UIColor) {
        if let url = Bundle.main.url(forResource: name, withExtension: "usdz", subdirectory: "Fighters"),
           let entity = try? Entity.load(contentsOf: url) {
            model = entity
            root.addChild(entity)
            loadClips(for: entity)
            Self.fixHairMaterials(in: entity)
        } else {
            // segnaposto finche' il modello non e' esportato
            let body = ModelEntity(mesh: .generateBox(width: 0.45, height: 1.8, depth: 0.3, cornerRadius: 0.12),
                                   materials: [SimpleMaterial(color: tint, roughness: 0.6, isMetallic: false)])
            body.position.y = 0.9
            root.addChild(body)
            model = body
        }
    }

    /// Le ciocche (hair cards) devono essere visibili da entrambi i lati e usare
    /// l'alpha della texture come ritaglio netto.
    private static func fixHairMaterials(in entity: Entity) {
        if entity.name.lowercased().contains("hair"), var model = entity.components[ModelComponent.self] {
            model.materials = model.materials.map { material in
                guard var pbr = material as? PhysicallyBasedMaterial else { return material }
                pbr.faceCulling = .none
                pbr.opacityThreshold = 0.5
                return pbr
            }
            entity.components.set(model)
        }
        for child in entity.children {
            fixHairMaterials(in: child)
        }
    }

    private func loadClips(for entity: Entity) {
        guard let animation = entity.availableAnimations.first,
              let url = Bundle.main.url(forResource: name + ".clips", withExtension: "json", subdirectory: "Fighters"),
              let data = try? Data(contentsOf: url),
              let table = try? JSONDecoder().decode(ClipTable.self, from: data) else { return }
        clipTable = table
        for (clipName, clip) in table.clips {
            let view = AnimationView(source: animation.definition,
                                     name: clipName,
                                     repeatMode: clip.loop ? .repeat : .none,
                                     fillMode: clip.loop ? [] : .forwards,
                                     trimStart: clip.start / table.fps,
                                     trimEnd: clip.end / table.fps)
            if let resource = try? AnimationResource.generate(with: view) {
                resources[clipName] = resource
            }
        }
    }

    // MARK: animazioni

    func play(_ clip: String, restart: Bool = false, blend: TimeInterval = 0.12) {
        guard restart || clip != currentClip else { return }
        currentClip = clip
        guard let model, let resource = resources[clip] else { return }
        playback = model.playAnimation(resource, transitionDuration: blend, startsPaused: false)
    }

    // MARK: logica

    var isBusy: Bool {
        switch state {
        case .attacking, .hit, .ko, .win: return true
        default: return false
        }
    }

    var isActiveFrame: Bool {
        guard let move, state == .attacking else { return false }
        return moveTime >= move.activeStart && moveTime <= move.activeEnd && !moveHasHit
    }

    func startMove(_ data: MoveData) {
        guard !isBusy else { return }
        move = data
        moveTime = 0
        moveHasHit = false
        state = .attacking
        play(data.clip, restart: true, blend: 0.06)
    }

    func registerHit() { moveHasHit = true }

    func takeHit(damage: Float, stun: Double, blocked: Bool) {
        guard state != .ko else { return }
        if blocked {
            health = max(0, health - damage * 0.1)
            x -= facing * 0.12
            play("block", restart: true, blend: 0.04)
            return
        }
        health = max(0, health - damage)
        x -= facing * 0.25
        move = nil
        if health <= 0 {
            state = .ko
            play("ko", restart: true, blend: 0.05)
        } else {
            state = .hit(remaining: stun)
            play("hit", restart: true, blend: 0.03)
        }
    }

    func celebrate() {
        state = .win
        play("win", blend: 0.2)
    }

    /// Aggiorna stato e animazione. `walk` e' la direzione desiderata rispetto all'avversario
    /// (+1 avanti, -1 indietro), `guarding` se si tiene la guardia.
    func update(dt: Double, walk: Float, guarding: Bool) {
        switch state {
        case .attacking:
            moveTime += dt
            if let move, moveTime >= move.duration {
                self.move = nil
                state = .idle
            }
        case .hit(let remaining):
            let left = remaining - dt
            state = left <= 0 ? .idle : .hit(remaining: left)
        case .ko, .win:
            break
        default:
            if guarding {
                state = .guarding
                play("guard", blend: 0.08)
            } else if walk > 0.2 {
                state = .walkForward
                x += facing * Self.walkSpeed * Float(dt) * min(1, walk)
                play("walk_fwd")
            } else if walk < -0.2 {
                state = .walkBack
                x -= facing * Self.walkSpeed * 0.8 * Float(dt) * min(1, -walk)
                play("walk_back")
            } else {
                state = .idle
                play("idle", blend: 0.18)
            }
        }
        root.position = [x, 0, 0]
        // i modelli esportati guardano verso +Z: ruoto di +/-90 gradi per guardare lungo X
        root.orientation = simd_quatf(angle: facing > 0 ? .pi / 2 : -.pi / 2, axis: [0, 1, 0])
    }
}
