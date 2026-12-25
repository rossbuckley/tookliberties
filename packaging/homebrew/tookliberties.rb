# For a tap, rossbuckley/homebrew-tap: copy this to Formula/tookliberties.rb there. The file is installed exactly
# as it was released, so `tookliberties --doctor` shows the hash in SHA256SUMS.
class Tookliberties < Formula
  desc "Shows the decisions in a change that nobody asked for, hardest to undo first"
  homepage "https://tookliberties.com"
  url "https://github.com/rossbuckley/tookliberties/releases/download/v0.7.1/tookliberties"
  sha256 "227b5bdccdf75d27a3a965cf9ce2855253ab27797ad6bd083dbee8cd450ae7f4"
  license "MIT"

  uses_from_macos "python"

  def install
    bin.install "tookliberties"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/tookliberties --version")
  end
end
