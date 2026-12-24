# For a tap, rossbuckley/homebrew-tap: copy this to Formula/tookliberties.rb there. The file is installed exactly
# as it was released, so `tookliberties --doctor` shows the hash in SHA256SUMS.
class Tookliberties < Formula
  desc "Shows the decisions in a change that nobody asked for, hardest to undo first"
  homepage "https://tookliberties.com"
  url "https://github.com/rossbuckley/tookliberties/releases/download/v0.7.0/tookliberties"
  sha256 "6af7962dad66f104a8bba492d01cd809cbe6684c2ccc60b0e665470c30418d21"
  license "MIT"

  uses_from_macos "python"

  def install
    bin.install "tookliberties"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/tookliberties --version")
  end
end
