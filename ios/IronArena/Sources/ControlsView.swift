import SwiftUI
import UIKit

/// Joystick a sinistra, tasti a destra.
struct ControlsView: View {
    let input: InputState

    var body: some View {
        HStack {
            Joystick(input: input)
                .padding(.leading, 50)
            Spacer()
            ActionButtons(input: input)
                .padding(.trailing, 46)
        }
        .padding(.bottom, 34)
        .frame(maxHeight: .infinity, alignment: .bottom)
    }
}

struct Joystick: View {
    let input: InputState
    @State private var knob: CGSize = .zero
    private let radius: CGFloat = 60

    var body: some View {
        ZStack {
            Circle().fill(Color.white.opacity(0.12))
                .overlay(Circle().stroke(Color.white.opacity(0.35), lineWidth: 2))
                .frame(width: radius * 2, height: radius * 2)
            Circle().fill(Color.white.opacity(0.55))
                .frame(width: 54, height: 54)
                .offset(knob)
        }
        .contentShape(Circle().inset(by: -30))
        .gesture(
            DragGesture(minimumDistance: 0)
                .onChanged { value in
                    var v = value.translation
                    let len = sqrt(v.width * v.width + v.height * v.height)
                    if len > radius {
                        v = CGSize(width: v.width / len * radius, height: v.height / len * radius)
                    }
                    knob = v
                    input.stick = SIMD2(Float(v.width / radius), Float(-v.height / radius))
                }
                .onEnded { _ in
                    withAnimation(.spring(duration: 0.15)) { knob = .zero }
                    input.stick = .zero
                }
        )
    }
}

struct ActionButtons: View {
    let input: InputState
    private let haptic = UIImpactFeedbackGenerator(style: .medium)

    var body: some View {
        VStack(alignment: .trailing, spacing: 14) {
            HStack(spacing: 16) {
                tapButton("PUGNO", color: .orange) { input.press(.punch) }
                tapButton("CALCIO", color: .red) { input.press(.kick) }
            }
            holdButton("GUARDIA", color: .blue)
        }
    }

    private func tapButton(_ title: String, color: Color, action: @escaping () -> Void) -> some View {
        Text(title)
            .font(.system(size: 13, weight: .heavy))
            .foregroundStyle(.white)
            .frame(width: 84, height: 84)
            .background(Circle().fill(color.opacity(0.55)))
            .overlay(Circle().stroke(Color.white.opacity(0.6), lineWidth: 2))
            .onTapGesture {
                haptic.impactOccurred()
                action()
            }
    }

    private func holdButton(_ title: String, color: Color) -> some View {
        Text(title)
            .font(.system(size: 13, weight: .heavy))
            .foregroundStyle(.white)
            .frame(width: 120, height: 52)
            .background(Capsule().fill(color.opacity(0.5)))
            .overlay(Capsule().stroke(Color.white.opacity(0.6), lineWidth: 2))
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { _ in input.guardHeld = true }
                    .onEnded { _ in input.guardHeld = false }
            )
    }
}
