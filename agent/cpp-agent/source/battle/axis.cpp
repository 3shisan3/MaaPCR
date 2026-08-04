#include "axis.h"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <fstream>
#include <sstream>

namespace maapcr::battle
{
namespace
{
// ---------------------------------------------------------------------------
// Minimal JSON reader.
//
// MaaPCR deliberately avoids a third-party JSON dependency. The axis format is
// small and fully under our control, so a hand-written recursive reader that
// covers objects / arrays / strings / numbers / bools / null is enough.
// ---------------------------------------------------------------------------
class Reader
{
public:
    explicit Reader(const std::string& text)
        : text_(text)
    {
    }

    void skip_ws()
    {
        while (pos_ < text_.size() && std::isspace(static_cast<unsigned char>(text_[pos_]))) {
            ++pos_;
        }
    }

    char peek()
    {
        skip_ws();
        return pos_ < text_.size() ? text_[pos_] : '\0';
    }

    bool consume(char expected)
    {
        skip_ws();
        if (pos_ < text_.size() && text_[pos_] == expected) {
            ++pos_;
            return true;
        }
        return false;
    }

    bool expect(char c, std::string& error)
    {
        if (consume(c)) {
            return true;
        }
        error = std::string("expected '") + c + "' at offset " + std::to_string(pos_);
        return false;
    }

    bool read_string(std::string& out, std::string& error)
    {
        if (!expect('"', error)) {
            return false;
        }
        out.clear();
        while (pos_ < text_.size()) {
            const char c = text_[pos_++];
            if (c == '"') {
                return true;
            }
            if (c != '\\') {
                out.push_back(c);
                continue;
            }
            if (pos_ >= text_.size()) {
                break;
            }
            const char esc = text_[pos_++];
            switch (esc) {
            case '"': out.push_back('"'); break;
            case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;
            case 'n': out.push_back('\n'); break;
            case 't': out.push_back('\t'); break;
            case 'r': out.push_back('\r'); break;
            case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;
            case 'u': {
                // Keep the raw \uXXXX sequence: axis notes may contain CJK text but
                // we never need to interpret it, only carry it through.
                out.append("\\u");
                for (int i = 0; i < 4 && pos_ < text_.size(); ++i) {
                    out.push_back(text_[pos_++]);
                }
                break;
            }
            default:
                out.push_back(esc);
                break;
            }
        }
        error = "unterminated string";
        return false;
    }

    bool read_number(double& out, std::string& error)
    {
        skip_ws();
        const size_t start = pos_;
        if (pos_ < text_.size() && (text_[pos_] == '-' || text_[pos_] == '+')) {
            ++pos_;
        }
        while (pos_ < text_.size()
               && (std::isdigit(static_cast<unsigned char>(text_[pos_])) || text_[pos_] == '.' || text_[pos_] == 'e'
                   || text_[pos_] == 'E' || text_[pos_] == '-' || text_[pos_] == '+')) {
            ++pos_;
        }
        if (pos_ == start) {
            error = "expected number at offset " + std::to_string(pos_);
            return false;
        }
        out = std::strtod(text_.substr(start, pos_ - start).c_str(), nullptr);
        return true;
    }

    bool read_literal(const char* literal)
    {
        skip_ws();
        const size_t len = std::string(literal).size();
        if (text_.compare(pos_, len, literal) == 0) {
            pos_ += len;
            return true;
        }
        return false;
    }

    // Skip any value we do not care about (nested objects/arrays included).
    bool skip_value(std::string& error)
    {
        skip_ws();
        const char c = peek();
        if (c == '"') {
            std::string dummy;
            return read_string(dummy, error);
        }
        if (c == '{' || c == '[') {
            const char open = c;
            const char close = (open == '{') ? '}' : ']';
            consume(open);
            int depth = 1;
            while (pos_ < text_.size() && depth > 0) {
                const char ch = text_[pos_];
                if (ch == '"') {
                    std::string dummy;
                    if (!read_string(dummy, error)) {
                        return false;
                    }
                    continue;
                }
                if (ch == open) {
                    ++depth;
                }
                else if (ch == close) {
                    --depth;
                }
                ++pos_;
            }
            if (depth != 0) {
                error = "unbalanced brackets";
                return false;
            }
            return true;
        }
        if (read_literal("true") || read_literal("false") || read_literal("null")) {
            return true;
        }
        double dummy = 0;
        return read_number(dummy, error);
    }

    // Read an int array of at least `min_count` elements into `out`.
    bool read_int_array(std::vector<int>& out, size_t min_count, std::string& error)
    {
        if (!expect('[', error)) {
            return false;
        }
        out.clear();
        if (consume(']')) {
            if (out.size() < min_count) {
                error = "int array too short";
                return false;
            }
            return true;
        }
        while (true) {
            double v = 0;
            if (!read_number(v, error)) {
                return false;
            }
            out.push_back(static_cast<int>(v));
            if (consume(',')) {
                continue;
            }
            if (!expect(']', error)) {
                return false;
            }
            break;
        }
        if (out.size() < min_count) {
            error = "int array too short, expected at least " + std::to_string(min_count);
            return false;
        }
        return true;
    }

    // Read a string, or an array of strings, appending into `out`.
    bool read_string_or_array(std::vector<std::string>& out, std::string& error)
    {
        skip_ws();
        if (peek() == '[') {
            consume('[');
            if (consume(']')) {
                return true;
            }
            while (true) {
                std::string item;
                if (!read_string(item, error)) {
                    return false;
                }
                out.push_back(item);
                if (consume(',')) {
                    continue;
                }
                return expect(']', error);
            }
        }
        std::string single;
        if (!read_string(single, error)) {
            return false;
        }
        out.push_back(single);
        return true;
    }

private:
    const std::string& text_;
    size_t pos_ = 0;
};

bool parse_condition(Reader& r, Condition& cond, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "template") {
            if (!r.read_string_or_array(cond.templates, error)) return false;
        }
        else if (key == "text") {
            if (!r.read_string_or_array(cond.texts, error)) return false;
        }
        else if (key == "roi") {
            std::vector<int> roi;
            if (!r.read_int_array(roi, 4, error)) return false;
            cond.has_roi = true;
            cond.roi_x = roi[0];
            cond.roi_y = roi[1];
            cond.roi_w = roi[2];
            cond.roi_h = roi[3];
        }
        else if (key == "threshold") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            cond.threshold = v;
        }
        else if (key == "timeout") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            cond.timeout_ms = static_cast<int>(v);
        }
        else if (key == "on_timeout") {
            std::string mode;
            if (!r.read_string(mode, error)) return false;
            cond.on_timeout = (mode == "abort") ? OnTimeout::Abort : OnTimeout::Skip;
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_step(Reader& r, AxisStep& step, std::string& error)
{
    bool saw_at = false;
    bool saw_after = false;
    bool saw_when = false;

    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "at") {
            std::string clock;
            if (!r.read_string(clock, error)) return false;
            const auto seconds = parse_clock(clock);
            if (!seconds) {
                error = "malformed \"at\" value: " + clock;
                return false;
            }
            step.at_seconds = *seconds;
            saw_at = true;
        }
        else if (key == "after") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            step.after_ms = static_cast<int>(v);
            saw_after = true;
        }
        else if (key == "when") {
            if (!parse_condition(r, step.condition, error)) return false;
            saw_when = true;
        }
        else if (key == "unit") {
            if (!r.read_string(step.unit, error)) return false;
        }
        else if (key == "target") {
            std::vector<int> t;
            if (!r.read_int_array(t, 2, error)) return false;
            step.x = t[0];
            step.y = t[1];
        }
        else if (key == "swipe_to") {
            std::vector<int> t;
            if (!r.read_int_array(t, 2, error)) return false;
            step.swipe_x = t[0];
            step.swipe_y = t[1];
            step.has_swipe = true;
        }
        else if (key == "hold") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            step.hold_ms = static_cast<int>(v);
        }
        else if (key == "gap") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            step.gap_ms = static_cast<int>(v);
        }
        else if (key == "note") {
            if (!r.read_string(step.note, error)) return false;
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        if (!r.expect('}', error)) {
            return false;
        }
        break;
    }

    // Resolve the trigger. Priority: when > at > after > immediate.
    // A condition is the most specific intent, so it wins if several are present.
    if (saw_when && !step.condition.empty()) {
        step.trigger = Trigger::Condition;
    }
    else if (saw_at) {
        step.trigger = Trigger::GameTimer;
    }
    else if (saw_after) {
        step.trigger = Trigger::WallDelay;
    }
    else {
        step.trigger = Trigger::Immediate;
    }
    return true;
}

bool parse_units(Reader& r, std::map<std::string, std::pair<int, int>>& units, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string alias;
        if (!r.read_string(alias, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }
        std::vector<int> pos;
        if (!r.read_int_array(pos, 2, error)) {
            return false;
        }
        units[alias] = { pos[0], pos[1] };

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_party_member(Reader& r, PartyMember& member, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "template") {
            if (!r.read_string_or_array(member.templates, error)) return false;
        }
        else if (key == "name") {
            if (!r.read_string(member.name, error)) return false;
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_party(Reader& r, PartySpec& party, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "roi") {
            std::vector<int> roi;
            if (!r.read_int_array(roi, 4, error)) return false;
            party.has_roi = true;
            party.roi_x = roi[0];
            party.roi_y = roi[1];
            party.roi_w = roi[2];
            party.roi_h = roi[3];
        }
        else if (key == "threshold") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            party.threshold = v;
        }
        else if (key == "abort_on_mismatch") {
            if (r.read_literal("true")) {
                party.abort_on_mismatch = true;
            }
            else if (r.read_literal("false")) {
                party.abort_on_mismatch = false;
            }
            else {
                error = "abort_on_mismatch must be a boolean";
                return false;
            }
        }
        else if (key == "try_presets") {
            if (!r.read_int_array(party.try_presets, 0, error)) return false;
        }
        else if (key == "members") {
            if (!r.expect('[', error)) return false;
            if (!r.consume(']')) {
                while (true) {
                    PartyMember member;
                    if (!parse_party_member(r, member, error)) {
                        return false;
                    }
                    party.members.push_back(member);
                    if (r.consume(',')) {
                        continue;
                    }
                    if (!r.expect(']', error)) {
                        return false;
                    }
                    break;
                }
            }
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_want(Reader& r, ToggleWant& want, std::string& error, const std::string& what)
{
    std::string mode;
    if (!r.read_string(mode, error)) {
        return false;
    }
    if (mode == "off") {
        want = ToggleWant::Off;
    }
    else if (mode == "on") {
        want = ToggleWant::On;
    }
    else if (mode == "any") {
        want = ToggleWant::DontCare;
    }
    else {
        error = what + " must be \"off\", \"on\" or \"any\", got \"" + mode + "\"";
        return false;
    }
    return true;
}

bool parse_toggle(Reader& r, Toggle& toggle, std::string& error, const char* what)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "want") {
            if (!parse_want(r, toggle.want, error, std::string(what) + ".want")) return false;
        }
        else if (key == "roi") {
            std::vector<int> roi;
            if (!r.read_int_array(roi, 4, error)) return false;
            toggle.has_roi = true;
            toggle.roi_x = roi[0];
            toggle.roi_y = roi[1];
            toggle.roi_w = roi[2];
            toggle.roi_h = roi[3];
        }
        else if (key == "label") {
            if (!r.read_string_or_array(toggle.labels, error)) return false;
        }
        else if (key == "on_lower") {
            if (!r.read_int_array(toggle.on_lower, 1, error)) return false;
        }
        else if (key == "on_upper") {
            if (!r.read_int_array(toggle.on_upper, 1, error)) return false;
        }
        else if (key == "on_count") {
            double v = 0;
            if (!r.read_number(v, error)) return false;
            toggle.on_count = static_cast<int>(v);
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_per_unit(Reader& r, std::map<std::string, ToggleWant>& per_unit, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string alias;
        if (!r.read_string(alias, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }
        ToggleWant want = ToggleWant::DontCare;
        if (!parse_want(r, want, error, "state.instant_ub.per_unit[\"" + alias + "\"]")) {
            return false;
        }
        per_unit[alias] = want;

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_instant_ub(Reader& r, InstantUbSpec& instant, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "global") {
            if (!parse_toggle(r, instant.global, error, "state.instant_ub.global")) return false;
        }
        else if (key == "per_unit") {
            if (!parse_per_unit(r, instant.per_unit, error)) return false;
        }
        else if (key == "bubble_offset") {
            std::vector<int> geom;
            if (!r.read_int_array(geom, 4, error)) return false;
            instant.has_bubble_geometry = true;
            instant.bubble_dx = geom[0];
            instant.bubble_dy = geom[1];
            instant.bubble_w = geom[2];
            instant.bubble_h = geom[3];
        }
        else if (key == "bubble_label") {
            if (!r.read_string_or_array(instant.bubble_labels, error)) return false;
        }
        else if (key == "allow_unit_fix") {
            if (r.read_literal("true")) {
                instant.allow_unit_fix = true;
            }
            else if (r.read_literal("false")) {
                instant.allow_unit_fix = false;
            }
            else {
                error = "state.instant_ub.allow_unit_fix must be a boolean";
                return false;
            }
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}

bool parse_state(Reader& r, BattleState& state, std::string& error)
{
    if (!r.expect('{', error)) {
        return false;
    }
    if (r.consume('}')) {
        return true;
    }
    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return false;
        }
        if (!r.expect(':', error)) {
            return false;
        }

        if (key == "auto") {
            if (!parse_toggle(r, state.auto_toggle, error, "state.auto")) return false;
        }
        else if (key == "instant_ub") {
            if (!parse_instant_ub(r, state.instant, error)) return false;
        }
        else if (!r.skip_value(error)) {
            return false;
        }

        if (r.consume(',')) {
            continue;
        }
        return r.expect('}', error);
    }
}
} // namespace

std::optional<int> parse_clock(const std::string& text)
{
    if (text.empty()) {
        return std::nullopt;
    }
    const auto colon = text.find(':');
    try {
        if (colon == std::string::npos) {
            const int seconds = std::stoi(text);
            return seconds >= 0 ? std::optional<int>(seconds) : std::nullopt;
        }
        const int minutes = std::stoi(text.substr(0, colon));
        const int seconds = std::stoi(text.substr(colon + 1));
        if (minutes < 0 || seconds < 0 || seconds > 59) {
            return std::nullopt;
        }
        return minutes * 60 + seconds;
    }
    catch (...) {
        return std::nullopt;
    }
}

int Axis::first_timer_seconds() const
{
    int best = 0;
    for (const auto& step : steps) {
        if (step.trigger == Trigger::GameTimer) {
            best = std::max(best, step.at_seconds);
        }
    }
    return best;
}

std::optional<Axis> parse_axis(const std::string& json_text, std::string& error)
{
    Reader r(json_text);
    Axis axis;

    if (!r.expect('{', error)) {
        return std::nullopt;
    }
    if (r.consume('}')) {
        error = "axis has no steps";
        return std::nullopt;
    }

    while (true) {
        std::string key;
        if (!r.read_string(key, error)) {
            return std::nullopt;
        }
        if (!r.expect(':', error)) {
            return std::nullopt;
        }

        if (key == "name") {
            if (!r.read_string(axis.name, error)) return std::nullopt;
        }
        else if (key == "author") {
            if (!r.read_string(axis.author, error)) return std::nullopt;
        }
        else if (key == "server") {
            if (!r.read_string(axis.server, error)) return std::nullopt;
        }
        else if (key == "version") {
            double v = 0;
            if (!r.read_number(v, error)) return std::nullopt;
            axis.version = static_cast<int>(v);
        }
        else if (key == "poll_interval") {
            double v = 0;
            if (!r.read_number(v, error)) return std::nullopt;
            axis.poll_interval_ms = std::max(50, static_cast<int>(v));
        }
        else if (key == "resolution") {
            std::vector<int> res;
            if (!r.read_int_array(res, 2, error)) return std::nullopt;
            axis.base_width = res[0];
            axis.base_height = res[1];
        }
        else if (key == "timer_roi") {
            std::vector<int> roi;
            if (!r.read_int_array(roi, 4, error)) return std::nullopt;
            axis.has_timer_roi = true;
            axis.timer_x = roi[0];
            axis.timer_y = roi[1];
            axis.timer_w = roi[2];
            axis.timer_h = roi[3];
        }
        else if (key == "units") {
            if (!parse_units(r, axis.units, error)) return std::nullopt;
        }
        else if (key == "party") {
            if (!parse_party(r, axis.party, error)) return std::nullopt;
        }
        else if (key == "state") {
            if (!parse_state(r, axis.state, error)) return std::nullopt;
        }
        else if (key == "steps") {
            if (!r.expect('[', error)) return std::nullopt;
            if (!r.consume(']')) {
                while (true) {
                    AxisStep step;
                    if (!parse_step(r, step, error)) {
                        return std::nullopt;
                    }
                    axis.steps.push_back(step);
                    if (r.consume(',')) {
                        continue;
                    }
                    if (!r.expect(']', error)) {
                        return std::nullopt;
                    }
                    break;
                }
            }
        }
        else if (!r.skip_value(error)) {
            return std::nullopt;
        }

        if (r.consume(',')) {
            continue;
        }
        if (!r.expect('}', error)) {
            return std::nullopt;
        }
        break;
    }

    if (axis.steps.empty()) {
        error = "axis has no steps";
        return std::nullopt;
    }
    if (axis.version != 2) {
        error = "unsupported axis version: " + std::to_string(axis.version) + " (expected 2)";
        return std::nullopt;
    }
    if (axis.base_width <= 0 || axis.base_height <= 0) {
        error = "invalid axis resolution";
        return std::nullopt;
    }

    // Resolve unit aliases into coordinates. Explicit target wins.
    for (size_t i = 0; i < axis.steps.size(); ++i) {
        AxisStep& step = axis.steps[i];
        if (step.x == 0 && step.y == 0 && !step.unit.empty()) {
            const auto it = axis.units.find(step.unit);
            if (it == axis.units.end()) {
                error = "step " + std::to_string(i) + " references unknown unit \"" + step.unit + "\"";
                return std::nullopt;
            }
            step.x = it->second.first;
            step.y = it->second.second;
        }
        if (step.x == 0 && step.y == 0) {
            error = "step " + std::to_string(i) + " has neither \"target\" nor a resolvable \"unit\"";
            return std::nullopt;
        }
    }

    // GameTimer steps must be non-increasing: the countdown only ever decreases,
    // so an axis asking to act at 1:10 and then at 1:20 can never be satisfied.
    int previous = -1;
    for (size_t i = 0; i < axis.steps.size(); ++i) {
        const AxisStep& step = axis.steps[i];
        if (step.trigger != Trigger::GameTimer) {
            continue;
        }
        if (previous >= 0 && step.at_seconds > previous) {
            error = "step " + std::to_string(i) + " waits for countdown " + std::to_string(step.at_seconds)
                    + "s but an earlier step already waited for " + std::to_string(previous)
                    + "s; the countdown only decreases";
            return std::nullopt;
        }
        previous = step.at_seconds;
    }

    // Party verification needs at least one template per member and a region to
    // search. Slot positions are deliberately not checked: PCR orders the lineup
    // by character attributes, so "which characters" fully determines "which slot".
    for (size_t i = 0; i < axis.party.members.size(); ++i) {
        if (axis.party.members[i].templates.empty()) {
            error = "party member " + std::to_string(i) + " has no \"template\" to match against";
            return std::nullopt;
        }
    }
    if (!axis.party.members.empty() && !axis.party.has_roi) {
        error = "party verification needs a \"roi\" covering the on-field portraits";
        return std::nullopt;
    }
    if (axis.party.members.size() > 5) {
        error = "party has " + std::to_string(axis.party.members.size()) + " members, at most 5 can be on the field";
        return std::nullopt;
    }
    for (const int preset : axis.party.try_presets) {
        if (preset < 1 || preset > 5) {
            error = "party.try_presets contains invalid preset " + std::to_string(preset) + " (must be 1..5)";
            return std::nullopt;
        }
    }

    // Enforcing a toggle state requires knowing where it is and how to tell
    // "engaged" from "idle". The label alone cannot do that — it is drawn in both
    // states — so the fill-colour signature is mandatory.
    const auto check_toggle = [&error](const Toggle& toggle, const char* what) -> bool {
        if (!toggle.active()) {
            return true;
        }
        if (!toggle.has_roi) {
            error = std::string(what) + ".want is set but \"roi\" is missing";
            return false;
        }
        if (toggle.on_lower.empty() || toggle.on_upper.empty()) {
            error = std::string(what)
                    + ".want is set but \"on_lower\"/\"on_upper\" are missing; the label is drawn in both "
                      "states, so the fill colour is what tells them apart";
            return false;
        }
        if (toggle.on_lower.size() != toggle.on_upper.size()) {
            error = std::string(what) + ".on_lower and .on_upper must have the same number of channels";
            return false;
        }
        return true;
    };
    if (!check_toggle(axis.state.auto_toggle, "state.auto")) {
        return std::nullopt;
    }
    if (!check_toggle(axis.state.instant.global, "state.instant_ub.global")) {
        return std::nullopt;
    }

    // Per-character instant-UB checks read the bubble above each unit, positioned
    // relative to that unit's tap point.
    InstantUbSpec& instant = axis.state.instant;
    if (instant.has_per_unit()) {
        if (!instant.has_bubble_geometry) {
            error = "state.instant_ub.per_unit is set but \"bubble_offset\" is missing; the per-character "
                    "state is read from the bubble above each unit";
            return std::nullopt;
        }
        if (instant.bubble_w <= 0 || instant.bubble_h <= 0) {
            error = "state.instant_ub.bubble_offset must have a positive width and height";
            return std::nullopt;
        }
        for (const auto& [alias, want] : instant.per_unit) {
            if (!axis.units.count(alias)) {
                error = "state.instant_ub.per_unit references unknown unit \"" + alias
                        + "\"; it must be a key of \"units\"";
                return std::nullopt;
            }
            if (want == ToggleWant::DontCare) {
                error = "state.instant_ub.per_unit[\"" + alias + "\"] is \"any\", which says nothing; drop the entry";
                return std::nullopt;
            }
        }

        // The global button is the AND of all characters, so the two halves of the
        // spec can contradict each other. Catch that at load time rather than
        // letting the replay flip-flop between them.
        if (instant.global.want == ToggleWant::On) {
            for (const auto& [alias, want] : instant.per_unit) {
                if (want == ToggleWant::Off) {
                    error = "state.instant_ub: global wants \"on\" but per_unit[\"" + alias
                            + "\"] wants \"off\"; the global button is on only when every character is on";
                    return std::nullopt;
                }
            }
        }
        if (instant.global.want == ToggleWant::Off) {
            const bool all_on = std::all_of(instant.per_unit.begin(), instant.per_unit.end(), [](const auto& kv) {
                return kv.second == ToggleWant::On;
            });
            if (all_on && instant.per_unit.size() >= axis.units.size() && !axis.units.empty()) {
                error = "state.instant_ub: global wants \"off\" but every per_unit entry wants \"on\"; "
                        "the global button would read on";
                return std::nullopt;
            }
        }
    }

    return axis;
}

std::optional<Axis> load_axis(const std::string& path, std::string& error)
{
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        error = "cannot open axis file: " + path;
        return std::nullopt;
    }
    std::ostringstream buffer;
    buffer << file.rdbuf();
    return parse_axis(buffer.str(), error);
}
} // namespace maapcr::battle
