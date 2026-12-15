using System.Drawing;
using System.Windows.Forms;

namespace AlyxMP
{
    /// <summary>
    /// "Are you sure?" with buttons big enough to hit through SteamVR's desktop view. No is the default: Enter
    /// and Esc both mean no.
    /// </summary>
    sealed class ConfirmForm : Form
    {
        public ConfirmForm(string question, string detail, string yes, string no)
        {
            Text = "Alyx Multiplayer";
            Theme.Apply(this);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = MinimizeBox = false;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.CenterParent;

            var head = Theme.Label(question, Theme.Big, Theme.Accent);
            head.Location = new Point(20, 18);
            var text = Theme.Label(detail);
            text.AutoSize = false;
            text.SetBounds(20, 46, 420, 40);
            var yesButton = Theme.Button(yes);
            yesButton.Font = Theme.Big;
            yesButton.SetBounds(20, 96, 204, 60);
            yesButton.DialogResult = DialogResult.Yes;
            var noButton = Theme.Button(no, true);
            noButton.SetBounds(236, 96, 204, 60);
            noButton.DialogResult = DialogResult.No;
            Controls.AddRange(new Control[] { noButton, yesButton, head, text });
            AcceptButton = CancelButton = noButton;
            ActiveControl = noButton;
            Theme.ScaleLayout(this, new Size(460, 176));
        }

        public static bool Ask(IWin32Window owner, string question, string detail, string yes, string no = "NO, GO BACK")
        {
            using (var f = new ConfirmForm(question, detail, yes, no)) return f.ShowDialog(owner) == DialogResult.Yes;
        }
    }
}
