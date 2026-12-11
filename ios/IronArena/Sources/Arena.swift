import RealityKit
import UIKit

/// Pavimento, luci e sfondo dell'arena.
enum Arena {
    static func build(into anchor: AnchorEntity) {
        // pavimento: pietra scura
        var floorMat = PhysicallyBasedMaterial()
        floorMat.baseColor = .init(tint: UIColor(red: 0.16, green: 0.15, blue: 0.14, alpha: 1))
        floorMat.roughness = .init(floatLiteral: 0.85)
        let floor = ModelEntity(mesh: .generatePlane(width: 16, depth: 8), materials: [floorMat])
        anchor.addChild(floor)

        // bordo del ring
        var lineMat = UnlitMaterial()
        lineMat.color = .init(tint: UIColor(red: 0.75, green: 0.12, blue: 0.10, alpha: 1))
        for z: Float in [-1.2, 1.2] {
            let line = ModelEntity(mesh: .generatePlane(width: 10, depth: 0.04), materials: [lineMat])
            line.position = [0, 0.002, z]
            anchor.addChild(line)
        }

        // muro di fondo
        var wallMat = PhysicallyBasedMaterial()
        wallMat.baseColor = .init(tint: UIColor(red: 0.08, green: 0.08, blue: 0.10, alpha: 1))
        wallMat.roughness = .init(floatLiteral: 0.9)
        let wall = ModelEntity(mesh: .generatePlane(width: 18, height: 7), materials: [wallMat])
        wall.position = [0, 3.5, -3.5]
        anchor.addChild(wall)

        // luce principale con ombre
        let sun = DirectionalLight()
        sun.light.intensity = 2600
        sun.light.color = UIColor(red: 1, green: 0.95, blue: 0.88, alpha: 1)
        sun.shadow = DirectionalLightComponent.Shadow(maximumDistance: 12, depthBias: 2)
        sun.look(at: [0, 0, 0], from: [-3, 6, 5], relativeTo: nil)
        anchor.addChild(sun)

        // controluce fredda per staccare le sagome
        let rim = DirectionalLight()
        rim.light.intensity = 1400
        rim.light.color = UIColor(red: 0.6, green: 0.7, blue: 1, alpha: 1)
        rim.look(at: [0, 1, 0], from: [3, 4, -5], relativeTo: nil)
        anchor.addChild(rim)

        // riempimento morbido
        let fill = PointLight()
        fill.light.intensity = 9000
        fill.light.attenuationRadius = 14
        fill.position = [0, 3, 4]
        anchor.addChild(fill)
    }
}
