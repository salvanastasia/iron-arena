import SwiftUI

struct HUDView: View {
    let hud: HUDState
    let onRestart: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .top, spacing: 14) {
                HealthBar(name: hud.playerName, value: hud.playerHealth, mirrored: false)
                Text("\(hud.timeLeft)")
                    .font(.system(size: 40, weight: .heavy, design: .rounded))
                    .monospacedDigit()
                    .foregroundStyle(.white)
                    .shadow(color: .black, radius: 3)
                    .frame(width: 70)
                HealthBar(name: hud.enemyName, value: hud.enemyHealth, mirrored: true)
            }
            .padding(.horizontal, 40)
            .padding(.top, 16)
            Spacer()
        }
        .overlay {
            if let banner = hud.banner {
                Text(banner)
                    .font(.system(size: 72, weight: .black, design: .rounded))
                    .italic()
                    .foregroundStyle(
                        LinearGradient(colors: [.white, Color(red: 1, green: 0.75, blue: 0.3)],
                                       startPoint: .top, endPoint: .bottom))
                    .shadow(color: .red.opacity(0.8), radius: 12)
                    .transition(.scale.combined(with: .opacity))
            }
        }
        .overlay(alignment: .bottom) {
            if hud.roundOver {
                Button("RIVINCITA", action: onRestart)
                    .font(.system(size: 22, weight: .heavy))
                    .padding(.horizontal, 28).padding(.vertical, 12)
                    .background(.red.opacity(0.85), in: Capsule())
                    .foregroundStyle(.white)
                    .padding(.bottom, 40)
            }
        }
        .animation(.spring(duration: 0.3), value: hud.banner)
        .allowsHitTesting(hud.roundOver)
    }
}

struct HealthBar: View {
    let name: String
    let value: Float
    let mirrored: Bool

    var body: some View {
        VStack(alignment: mirrored ? .trailing : .leading, spacing: 4) {
            GeometryReader { geo in
                ZStack(alignment: mirrored ? .trailing : .leading) {
                    Capsule().fill(Color.black.opacity(0.6))
                    Capsule()
                        .fill(LinearGradient(colors: barColors, startPoint: .top, endPoint: .bottom))
                        .frame(width: geo.size.width * CGFloat(max(0, value) / 100))
                        .animation(.easeOut(duration: 0.25), value: value)
                }
                .overlay(Capsule().stroke(Color.white.opacity(0.7), lineWidth: 1.5))
            }
            .frame(height: 20)
            Text(name)
                .font(.system(size: 14, weight: .heavy))
                .foregroundStyle(.white)
                .shadow(color: .black, radius: 2)
        }
    }

    private var barColors: [Color] {
        value > 30 ? [Color(red: 0.4, green: 0.85, blue: 1), Color(red: 0.1, green: 0.45, blue: 0.85)]
                   : [Color(red: 1, green: 0.5, blue: 0.3), Color(red: 0.8, green: 0.1, blue: 0.1)]
    }
}
