import Foundation
import Observation
import RealityKit
import UIKit
import Combine

/// Stato visibile dall'interfaccia (barre della vita, tempo, scritte).
@Observable
final class HUDState {
    var playerHealth: Float = 100
    var enemyHealth: Float = 100
    var timeLeft: Int = 60
    var banner: String? = "ROUND 1"
    var playerName = "REN KUROGANE"
    var enemyName = "VERA MORETTI"
    var roundOver = false
}

/// Ciclo di gioco: muove i lottatori, controlla i colpi, guida l'avversario.
final class Game {
    let hud = HUDState()
    let input = InputState()

    private let player = Fighter(name: "ren", tint: .darkGray)
    private let enemy = Fighter(name: "vera", tint: .systemTeal)
    private let camera = PerspectiveCamera()
    private var updateSub: Cancellable?
    private var clock: Double = 60
    private var introTime: Double = 1.4
    private var ai = SimpleAI()

    static let arenaHalfWidth: Float = 4.5
    static let minDistance: Float = 0.55

    func attach(to view: ARView) {
        let anchor = AnchorEntity(world: .zero)
        view.scene.addAnchor(anchor)
        Arena.build(into: anchor)

        player.x = -1.3
        enemy.x = 1.3
        anchor.addChild(player.root)
        anchor.addChild(enemy.root)

        camera.camera.fieldOfViewInDegrees = 38
        anchor.addChild(camera)
        updateCamera(dt: 1)

        updateSub = view.scene.subscribe(to: SceneEvents.Update.self) { [weak self] event in
            self?.update(dt: min(event.deltaTime, 1.0 / 20.0))
        }
    }

    func restart() {
        for f in [player, enemy] {
            f.health = 100
            f.state = .idle
        }
        player.x = -1.3
        enemy.x = 1.3
        clock = 60
        introTime = 1.4
        hud.banner = "ROUND 1"
        hud.roundOver = false
    }

    // MARK: fotogramma

    private func update(dt: Double) {
        player.facing = enemy.x >= player.x ? 1 : -1
        enemy.facing = -player.facing

        if introTime > 0 {
            introTime -= dt
            if introTime <= 0.4 { hud.banner = "FIGHT!" }
            if introTime <= 0 { hud.banner = nil }
            player.update(dt: dt, walk: 0, guarding: false)
            enemy.update(dt: dt, walk: 0, guarding: false)
            updateCamera(dt: dt)
            return
        }

        if !hud.roundOver {
            // giocatore: lo stick avanti/indietro e' relativo alla direzione in cui guarda
            let actions = input.consume()
            for a in actions {
                switch a {
                case .punch: player.startMove(Fighter.punch)
                case .kick: player.startMove(Fighter.kick)
                }
            }
            let walk = input.stick.x * player.facing
            player.update(dt: dt, walk: walk, guarding: input.guardHeld)

            let decision = ai.decide(me: enemy, opponent: player, dt: dt)
            if let attack = decision.attack { enemy.startMove(attack) }
            enemy.update(dt: dt, walk: decision.walk, guarding: decision.guarding)

            resolveHits(attacker: player, defender: enemy)
            resolveHits(attacker: enemy, defender: player)
            separate()

            clock -= dt
            checkRoundEnd()
        } else {
            _ = input.consume()
            player.update(dt: dt, walk: 0, guarding: false)
            enemy.update(dt: dt, walk: 0, guarding: false)
        }

        hud.playerHealth = player.health
        hud.enemyHealth = enemy.health
        hud.timeLeft = max(0, Int(clock.rounded(.up)))
        updateCamera(dt: dt)
    }

    private func resolveHits(attacker: Fighter, defender: Fighter) {
        guard attacker.isActiveFrame, let move = attacker.move else { return }
        let distance = abs(defender.x - attacker.x)
        guard distance <= move.reach else { return }
        attacker.registerHit()
        let blocked = defender.state == .guarding
        defender.takeHit(damage: move.damage, stun: move.stun, blocked: blocked)
    }

    /// Impedisce ai lottatori di compenetrarsi e di uscire dall'arena.
    private func separate() {
        let gap = abs(enemy.x - player.x)
        if gap < Self.minDistance {
            let push = (Self.minDistance - gap) / 2
            let dir: Float = enemy.x >= player.x ? 1 : -1
            player.x -= dir * push
            enemy.x += dir * push
        }
        player.x = max(-Self.arenaHalfWidth, min(Self.arenaHalfWidth, player.x))
        enemy.x = max(-Self.arenaHalfWidth, min(Self.arenaHalfWidth, enemy.x))
    }

    private func checkRoundEnd() {
        if player.state == .ko || enemy.state == .ko || clock <= 0 {
            hud.roundOver = true
            let playerWins = player.health > enemy.health
            if player.state == .ko || enemy.state == .ko {
                hud.banner = "K.O."
            } else {
                hud.banner = "TIME"
            }
            (playerWins ? player : enemy).celebrate()
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.6) { [weak self] in
                self?.hud.banner = playerWins ? "YOU WIN" : "YOU LOSE"
            }
        }
    }

    // MARK: camera laterale che segue i lottatori

    private var camX: Float = 0
    private var camDist: Float = 4.2

    private func updateCamera(dt: Double) {
        let mid = (player.x + enemy.x) / 2
        let spread = abs(player.x - enemy.x)
        let targetDist = max(3.6, min(6.0, 2.6 + spread * 1.1))
        let k = Float(min(1, dt * 4))
        camX += (mid - camX) * k
        camDist += (targetDist - camDist) * k
        camera.position = [camX, 1.35, camDist]
        camera.look(at: [camX, 1.05, 0], from: camera.position, relativeTo: nil)
    }
}

/// Avversario semplice: si avvicina, attacca a distanza utile, a volte para.
struct SimpleAI {
    private var thinkTimer: Double = 0
    private var walkIntent: Float = 0
    private var guardTime: Double = 0

    mutating func decide(me: Fighter, opponent: Fighter, dt: Double) -> (walk: Float, guarding: Bool, attack: MoveData?) {
        thinkTimer -= dt
        guardTime -= dt
        let distance = abs(opponent.x - me.x)
        var attack: MoveData?

        // reagisce agli attacchi in arrivo con una certa probabilita'
        if opponent.state == .attacking && distance < 1.4 && guardTime <= 0 && Double.random(in: 0...1) < 0.025 {
            guardTime = 0.5
        }
        if thinkTimer <= 0 {
            thinkTimer = Double.random(in: 0.25...0.6)
            if distance > 1.25 {
                walkIntent = 1
            } else if distance < 0.8 {
                walkIntent = Float.random(in: 0...1) < 0.4 ? -1 : 0
            } else {
                walkIntent = Float.random(in: 0...1) < 0.3 ? 1 : 0
            }
            if !me.isBusy && distance < 1.25 {
                let r = Float.random(in: 0...1)
                if r < 0.35 { attack = Fighter.punch } else if r < 0.6 { attack = Fighter.kick }
            }
        }
        return (walkIntent, guardTime > 0, attack)
    }
}
